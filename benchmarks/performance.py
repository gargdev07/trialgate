"""Offline paired performance checks. Each observation uses a new interpreter."""
import argparse
import csv
import gc
import io
import json
import os
import platform
import statistics
import subprocess
import sys
import tempfile
import time
from math import sin
from pathlib import Path


def _stream(n, directory):
    from trialgate import streaming
    from trialgate.core import require
    policy = dict(schema="paired/v1", name="scale", metric="mae", direction="lower",
                  baseline="base", candidate="trial",
                  tasks={"t": dict(units=["a"], rules={"mean": "1"})})
    left, right = directory/"truth.csv", directory/"estimates.csv"
    with left.open("wb") as a, right.open("wb") as b:
        a.write(b"task,unit,sample,target\n")
        b.write(b"task,unit,sample,target,baseline,candidate\n")
        for i in range(n):
            row = b"t,a,%09d,1" % i
            a.write(row+b"\n")
            b.write(row+b",3,2\n")
    pin = streaming.paired_pin(policy, left)

    def score():
        result = streaming.paired(policy, left, right, expect_policy=pin)
        require(result.gate == "PASS" and result.report["counts"] == [["t", "a", n]],
                "Incorrect stream decision or population")
        return result.sha256
    return score


def _prepare(case, directory):
    from trialgate.core import digest, require
    parts = case.split(":")
    kind = parts[0]
    require(len(parts) == {"groups": 4, "forward": 3}.get(kind, 2), "Invalid workload shape")
    n = int(parts[1])
    require(n > 0, "Size must be positive")
    if kind == "stream":
        return _stream(n, directory)
    if kind in ("history", "limit"):
        from trialgate.retrospective import player_gameweek
        header = "player_id,gameweek,prediction,actual,baseline,minutes,played\n"
        raw = (header + "".join(f"p{i%1000},{i//1000+1},{i%11}.75,{i%7},{i%4},90,1\n"
                                for i in range(n))).encode()
        if kind == "limit":
            require(n == 100000, "Boundary workload uses 100000 records")
            header = header.rstrip()+",model_version\n"
            rows = raw.splitlines()[1:]
            padding, extra = divmod(16_000_000-len(header)-sum(map(len, rows))-2*n, n)
            raw = header.encode()+b"".join(
                row+b","+b"v"*(padding+(i < extra))+b"\n" for i, row in enumerate(rows))
            require(len(raw) == 16_000_000, "Unexpected boundary size")
        return lambda: player_gameweek(raw, rolling_five=True).sha256
    if kind == "groups":
        from trialgate.subgroups import audit
        groups, draws = map(int, parts[2:])
        require(1 <= groups <= min(1000, n), "Invalid group count")
        data = ("id,y,m,b,g\n" + "".join(f"{i},{i%5},{i%3},{i%7},{i%groups}\n"
                                         for i in range(n))).encode()
        plan = dict(schema="subgroups/v1", key=["id"], target="y", candidate="m",
                    baseline="b", metric="mae", minimum_rows=2, minimum_units=2,
                    partitions=[dict(columns=["g"], purpose="exploratory")],
                    sampling=dict(kind="paired"), draws=draws, seed=123, test="none")
        pin = digest(plan)
        return lambda: audit(data, plan, expect_plan=pin).sha256
    if kind == "images":
        from trialgate.image_review import review
        from trialgate.images import cohort
        raw = io.StringIO()
        writer = csv.writer(raw)
        writer.writerow(["image_id", "true_label", "clean", "blur"])
        truth = {}
        for i in range(n):
            truth[str(i)] = str(i % 6)
            writer.writerow([i, i%6, i%6, (i+int(i%5 == 0))%6])
        data = raw.getvalue().encode()
        split = cohort(["train"], [], list(truth), [])
        plan = dict(schema="image-plan/v1", cohort=split, labels=list("012345"),
                    ordinal=False, truth=truth, views=["clean", "blur"], minimum=5,
                    groups=None, content=None, draws=200, seed=42,
                    training={"clean": digest(split["train"])}, resolution=None)
        pin = digest(plan)
        return lambda: review(data, plan, expect_plan=pin)["sha256"]
    if kind == "coverage":
        from tests.test_coverage_gate import fixture, audit
        data = fixture(1, 1)
        data["source"]["items"].extend(f"job{i}" for i in range(1, n))

        def check():
            result = audit(data)
            require(result.gate == ("PASS" if n == 1 else "UNKNOWN") and
                    result.report["counts"]["verified"] == 1, "Coverage mismatch")
            return result.sha256
        return check
    if kind == "replay":
        from trialgate import core
        policy = core.lock(json.loads(Path("examples/mae.json").read_text()))
        scores = "task,unit,arm,score\n" + "".join(
            f"forecast,{key},{arm},{score}\n" for key in "ab"
            for arm, score in (("control", 2), ("trial", 1)))
        saved = core.assess(policy, scores)

        def replay():
            for _ in range(n):
                core.replay(saved)
            return digest(saved)
        return replay
    if kind == "forward":
        from benchmarks.forward import EchoState, SparseESN, run
        values = [sin(i/13)+sin(i/7) for i in range(n)]
        require(parts[2] in ("on", "off", "binary"), "Invalid checkpoint mode")
        capture = parts[2] != "off"
        options = {"encoding": "binary64-v1"} if parts[2] == "binary" else {}
        return lambda: digest(run(values, start=n//3, season=24, candidate_factory=EchoState,
                                  reference_factory=SparseESN, seed=0, mode="persistent",
                                  capture=capture, **options))
    raise ValueError("Unknown workload")


def _one(case):
    with tempfile.TemporaryDirectory() as tmp:
        run = _prepare(case, Path(tmp))
        gc.collect()
        start, cpu = time.perf_counter(), time.process_time()
        pin = run()
        elapsed, used = time.perf_counter()-start, time.process_time()-cpu
        peak = None
        if sys.platform in ("linux", "darwin"):
            import resource
            peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
            if sys.platform == "darwin":
                peak /= 1024
        return dict(seconds=elapsed, cpu_seconds=used, peak_kib=peak, digest=pin)


def allocations(case, repeats):
    """Separate Python allocation probe. Never use traced runs as timing evidence."""
    import tracemalloc
    with tempfile.TemporaryDirectory() as tmp:
        run = _prepare(case, Path(tmp))
        pin = run()
        gc.collect()
        tracemalloc.start()
        try:
            samples = []
            for _ in range(repeats):
                if run() != pin:
                    raise ValueError("Report changed during allocation probe")
                gc.collect()
                samples.append(tracemalloc.get_traced_memory()[0])
            _, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
    return dict(case=case, retained_bytes=samples, peak_python_bytes=peak, digest=pin)


def measure(case, roots, repeats):
    observations = {name: [] for name in roots}
    script = str(Path(__file__).resolve())
    for i in range(repeats):
        for name in list(roots)[::(-1 if i%2 else 1)]:
            result = subprocess.run([sys.executable, script, "--worker", case],
                                    cwd=roots[name], check=True, text=True, stdout=subprocess.PIPE,
                                    env=dict(os.environ, PYTHONHASHSEED="0"), timeout=900)
            observations[name].append(json.loads(result.stdout))
    pins = {row["digest"] for rows in observations.values() for row in rows}
    if len(pins) != 1:
        raise ValueError(f"Output changed in {case}")
    medians = {name: {k: statistics.median(row[k] for row in rows) for k in
                      ("seconds", "cpu_seconds", "peak_kib") if rows[0][k] is not None}
               for name, rows in observations.items()}
    warnings = []
    if "base" in roots:
        for k, limit in (("seconds", 1.15), ("peak_kib", 1.20)):
            if k in medians["base"] and medians["current"][k] > medians["base"][k]*limit:
                warnings.append(k)
    return dict(case=case, observations=observations, medians=medians, review=warnings)


def checkpoints(size, repeats):
    """Rotate execution order across three capture modes on the same synthetic series."""
    modes = ["off", "on", "binary"]
    samples = {m: [] for m in modes}
    for i in range(repeats):
        for m in modes[i%3:] + modes[:i%3]:
            case = f"forward:{size}:{m}"
            samples[m].append(measure(case, {"current": Path.cwd()}, 1)["observations"]["current"][0])
    if any(len({v["digest"] for v in rows}) != 1 for rows in samples.values()):
        raise ValueError("Checkpoint replay changed")
    seconds = {m: statistics.median(v["seconds"] for v in rows) for m, rows in samples.items()}
    return dict(case=f"checkpoints:{size}", observations=samples, median_seconds=seconds,
                overhead={m: seconds[m]/seconds["off"]-1 for m in ("on", "binary")})


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("cases", nargs="*")
    parser.add_argument("--worker")
    parser.add_argument("--allocations", action="store_true")
    parser.add_argument("--base", type=Path)
    parser.add_argument("--repeat", type=int, default=3)
    args = parser.parse_args()
    if args.worker:
        sys.path.insert(0, str(Path.cwd()))
        print(json.dumps(_one(args.worker)))
    else:
        if not args.cases or args.repeat < 1:
            parser.error("Specify workloads and positive repeats")
        roots = {"current": Path.cwd()}
        if args.base:
            roots["base"] = args.base.resolve()
        for case in args.cases:
            if args.allocations:
                if args.base:
                    parser.error("Trace one revision at a time")
                result = allocations(case, args.repeat)
            elif case.startswith("checkpoints:"):
                if args.base:
                    parser.error("Use checkpoints without --base")
                result = checkpoints(int(case.split(":")[1]), args.repeat)
            else:
                result = measure(case, roots, args.repeat)
            print(json.dumps(dict(platform=platform.platform(), python=sys.version, **result)), flush=True)
