"""Multi-process decision checks using January 2024 NYC TLC data."""
import hashlib
import json
import shutil
import sys
import tempfile
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from decimal import Decimal
from itertools import groupby, islice
from pathlib import Path

from benchmarks.scale import peak_kib
from trialgate import sdk, streaming

ARCHIVE = "c4d59da7bbc8abaeeeb1727947ee93d9891a71acb42854bd80db1571b2030510"


def policy(units):
    return dict(schema="paired/v1", name="taxi", metric="mae", direction="lower",
                baseline="constant", candidate="distance",
                tasks={"fare": dict(units=units, rules={"mean": "1"})})


def evaluate(work, units, pin, short):
    start = time.perf_counter()
    try:
        result = streaming.paired(policy(units), work / "targets",
                                  work / ("short" if short else "predictions"), expect_policy=pin)
    except sdk.InputError as exc:
        if not short or "shorter" not in str(exc):
            raise
        return dict(gate="REJECTED", seconds=time.perf_counter()-start, peak_kib=peak_kib())
    duration = time.perf_counter() - start
    report = result.report
    return dict(gate=result.gate, seconds=duration, peak_kib=peak_kib(), digest=result.sha256,
                observations=report["counts"], scores=report["scores"])


def prepare(source, work):
    import duckdb

    db = duckdb.connect(config={"threads": 1, "memory_limit": "1GB"})
    db.read_parquet(str(source), file_row_number=True).create_view("trips")
    db.execute("""
        create table retained as
        select printf('z%03dh%02d', PULocationID::integer, hour(tpep_pickup_datetime)) as unit,
               printf('%08d', file_row_number) as sample,
               round(fare_amount * 100)::integer as target,
               round((3 + 3.5 * trip_distance) * 100)::integer as candidate
        from trips
        where tpep_pickup_datetime >= '2024-01-01' and tpep_pickup_datetime < '2024-02-01'
        and PULocationID between 1 and 265 and fare_amount between 0 and 1000
        and trip_distance between 0 and 200
        order by unit, sample
    """)
    for name, extra in [("targets", ""), ("predictions", ", 1500 as baseline, candidate")]:
        db.sql(f"select 'fare' as task, unit, sample, target{extra} from retained order by unit, sample"
               ).write_csv(str(work / name), header=True, sep=",")
    shutil.copyfile(work / "predictions", work / "short")
    with (work / "short").open("rb+") as out:
        out.seek(-256, 2)
        tail = out.read()
        out.seek(tail.rstrip(b"\n").rindex(b"\n") + 1 - len(tail), 2)
        out.truncate()
    groups = db.sql("""
        select unit, count(*), sum(abs(target - 1500)), sum(abs(target - candidate))
        from retained group by unit order by unit
    """).fetchall()
    print("Source, retained, units", db.sql("select count(*) from trips").fetchone()[0],
          sum(row[1] for row in groups), len(groups), flush=True)
    db.close()
    return groups


def controls(work, units):
    counts = Counter()
    with (work / "predictions").open() as predictions:
        header = next(predictions)
        groups = groupby(predictions, key=lambda s: s.split(",")[1])
        for expected_unit, (unit, rows) in zip(units[:256], groups):
            if expected_unit != unit:
                raise RuntimeError("Group mismatch")
            sample = [r.strip().split(",") for r in islice(rows, 16)]
            left = work / "key"
            right = work / "export"
            left.write_bytes(("task,unit,sample,target\n" +
                              "".join(",".join(r[:4]) + "\n" for r in sample)).encode())
            p = policy([unit])
            pin = streaming.paired_pin(p, left)
            baseline = sum(abs(int(r[3]) - 1500) for r in sample)
            for spec in ("perfect", "tie", "observed", "degraded", "missing"):
                values = [{"perfect": r[3], "tie": r[4], "observed": r[5],
                           "degraded": "500000", "missing": r[5]}[spec] for r in sample]
                error = sum(abs(int(r[3]) - int(v)) for r, v in zip(sample, values, strict=True))
                expected = "ERROR" if spec == "missing" else "PASS" if error <= baseline else "FAIL"
                body = [",".join(r[:5] + [v]) + "\n" for r, v in zip(sample, values, strict=True)]
                if spec == "missing":
                    body.pop()
                right.write_bytes((header + "".join(body)).encode())
                try:
                    gate = streaming.paired(p, left, right, expect_policy=pin).gate
                except sdk.InputError:
                    gate = "ERROR"
                counts[expected, gate] += 1
    print("Expected / observed", sorted(counts.items()), flush=True)
    if sum(counts.values()) != 1280 or any(a != b for a, b in counts):
        raise RuntimeError("Decision mismatch")


def run(source, work):
    if hashlib.sha256(source.read_bytes()).hexdigest() != ARCHIVE:
        raise ValueError("Unexpected taxi snapshot")
    groups = prepare(source, work)
    units = [row[0] for row in groups]
    controls(work, units)
    pin = streaming.paired_pin(policy(units), work / "targets")
    observations = [["fare", unit, n] for unit, n, _, _ in groups]
    expected = [f"{Decimal(total) / n:.12f}" for _, n, a, b in groups for total in (a, b)]
    sums = [sum(map(Decimal, expected[i::2])) for i in (0, 1)]
    gate = "PASS" if sums[1] <= sums[0] else "FAIL"
    print("Mean unit MAE in cents", [str(s / len(units)) for s in sums], gate, flush=True)
    start = time.perf_counter()
    with ProcessPoolExecutor(max_workers=3) as pool:
        tasks = [pool.submit(evaluate, work, units, pin, short) for short in (False, False, True)]
        first, second, missing = [task.result() for task in tasks]
    print("Concurrent wall seconds", time.perf_counter()-start)
    for result in (first, second):
        scores = [row.split(",")[-1] for row in result.pop("scores").splitlines()[1:]]
        if (scores != expected or result.pop("observations") != observations or result["gate"] != gate):
            raise RuntimeError("SQL reference mismatch")
    if first["digest"] != second["digest"] or missing["gate"] != "REJECTED":
        raise RuntimeError("Concurrency or truncation check failed")
    if first["digest"] != "ee953f461e6534443ee7df1e522e5ae19eb850477195b3b01f832453bd2846f7":
        raise RuntimeError("Multi-unit report drift")
    print(json.dumps([first, second, missing]))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        run(Path(sys.argv[1]), Path(tmp))
