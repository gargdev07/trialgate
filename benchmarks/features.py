"""Run the v1 mixed-feature study on pinned inputs."""
import argparse
import csv
import json
import re
from datetime import date
from fractions import Fraction
from pathlib import Path
from random import Random
from urllib.request import urlopen

from trialgate.diagnostics import CASES, inspect_splits
from .metadata import wilson
from .validate import POLICY, sha

FILES = {
    189: "689fd221159cd78b07a50087992c9d9472a4eb26527cdc8e896a708a2013ebcf",
    275: "e03de4ee4ef4dc376ac6e04bf829673c6269e8eba5c60fa121640fa2f829504f",
}
RESULTS = Path(__file__).with_name("features-v1.json")
HEADERS = {189: "num:age,num:time,cat:sex",
           275: "num:hour,num:temp,num:humidity,cat:working,cat:weather"}


def load(folder, dataset, download=False):
    path = folder / f"{dataset}.csv"
    if download and not path.exists():
        with urlopen(f"https://archive.ics.uci.edu/static/public/{dataset}/data.csv", timeout=30) as f:
            raw = f.read(2_000_000)
        if sha(raw) != FILES[dataset]:
            raise ValueError("UCI download drift")
        folder.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as stream:
            stream.write(raw)
    raw = path.read_bytes()
    if sha(raw) != FILES[dataset]:
        raise ValueError("UCI input drift")
    reader = csv.reader(raw.decode().splitlines())
    next(reader)
    return list(reader)


def public(dataset, rows, injected):
    for i, row in enumerate(rows):
        if dataset == 189:
            group = int(row[0])
            train = group % 2 == 1
            target = int(Fraction(row[-2]) >= 20)
            values = [row[1], row[3], row[2]]
            content = row[4:-2]
        else:
            group = (date.fromisoformat(row[1]) - date(2011, 1, 1)).days // 7
            train = group < 52
            target = int(int(row[-1]) >= 150)
            values = [row[j] for j in (5, 10, 12, 8, 9)]
            content = row[1:-3]
        if injected:
            values.append(str(1000*target + i%100))
        yield train, group, target, sha(json.dumps(content).encode()), values


def synthetic(seed, strength):
    rng = Random(seed)
    for group in range(64):
        base = rng.randrange(2)
        for j in range(3):
            label = base ^ (rng.randrange(4) == 0)
            x, z, category = rng.randrange(1000), rng.randrange(1000), rng.randrange(2)
            if rng.randrange(100) < strength:
                x = 500*label + x%500
            yield group < 32, group, label, sha(f"{seed}/{group}/{j}".encode()), [x, z, category, z//250]


def inputs(header, samples):
    cases = [",".join(CASES)]
    outputs = ["sample,clean,degraded"]
    fields = ["split,sample," + header]
    for i, (train, group, label, digest, values) in enumerate(samples):
        part = "train" if train else "test"
        cases.append(f"{part},{i},{group},{group},{digest},{group%2},base,{label}")
        fields.append(f"{part},{i}," + ",".join(map(str, values)))
        if not train:
            outputs.append(f"{i},0,0")
    return tuple("\n".join(lines) for lines in (cases, outputs, fields))


def evaluate(header, samples):
    cases, outputs, features = inputs(header, samples)
    policy = json.dumps(dict(json.loads(POLICY.read_text()), stress="identity"))
    return inspect_splits(cases, outputs, policy, features=features)["feature_tests"]


def compact(result):
    # Exact sufficient counts retain the ability to reconstruct both tails.
    return {key: [r["wins"], r["losses"], r["lift"], r["signal"]] if "p" in r else None
            for key, r in result["fields"].items()}


def simulate(strength):
    runs = {}
    raw = adjusted = other = hits = complete = 0
    lifts = []
    for seed in range(504000, 504300):
        report = evaluate("num:x,num:z,cat:c,cat:q", synthetic(seed, strength))
        runs[str(seed)] = compact(report)
        if report["status"] != "ESTIMATED":
            continue
        complete += 1
        fields = report["fields"]
        raw += any(Fraction(r["lift"]) > 0 and Fraction(r["p"]) <= Fraction(1, 20)
                   for r in fields.values())
        adjusted += any(r["signal"] for r in fields.values())
        other += any(r["signal"] for k, r in fields.items() if k != "x")
        hits += fields["x"]["signal"]
        lifts.append(Fraction(fields["x"]["lift"]))
    counts = dict(raw=raw, adjusted=adjusted, other=other, x=hits)
    return dict(complete=complete, unavailable=len(runs)-complete, counts=counts,
                mean_x_lift=round(float(sum(lifts)/complete), 7) if complete else None,
                intervals={k: wilson(v, complete) for k, v in counts.items()} if complete else {},
                runs=runs)


def study(folder, download=False):
    result = {}
    for dataset, header in HEADERS.items():
        rows = load(folder, dataset, download)
        result[str(dataset)] = dict(recorded=evaluate(header, public(dataset, rows, False)),
                                    planted=evaluate(header+",num:proxy", public(dataset, rows, True)))
    result["synthetic"] = {str(s): simulate(s) for s in (0, 35, 100)}
    return result


def format_results(results):
    # Keep aggregate tables readable and each simulation replicate on one line.
    text = json.dumps(results, sort_keys=True, indent=2)
    return re.sub(r'(?ms)^        "[0-9]{6}": \{.*?^        \}',
                  lambda m: "        " + " ".join(m.group().split()), text)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("runs/advanced"))
    parser.add_argument("--download", action="store_true")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    results = study(args.data, args.download)
    if args.check:
        if results != json.loads(RESULTS.read_text()):
            raise SystemExit("Feature study drift")
        print("Matched mixed feature study")
    else:
        print(format_results(results))
