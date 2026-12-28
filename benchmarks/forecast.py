"""Offline controlled audit of UCI daily counts. See forecast-v1.md."""
import argparse
import csv
import io
import json
import math
import zipfile
from datetime import date, timedelta
from decimal import Decimal
from hashlib import sha256
from pathlib import Path

from trialgate.core import digest
from trialgate.forecast import assess

PIN = "b70182d0d0508e9abbb79306ce5c0cec34869000f8220175ac83d11dbe845401"
ARMS = ("week_mean", "yesterday", "last_week")


def load(path):
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != PIN:
        raise ValueError("Unexpected archive")
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        days = list(csv.DictReader(archive.read("day.csv").decode().splitlines()))
    start = date(2011, 1, 1)
    if [r["dteday"] for r in days] != [str(start + timedelta(days=i)) for i in range(731)]:
        raise ValueError("Unexpected daily schedule")
    return days


def export(days):
    targets = {}
    predictions = {arm: dict(rows={}, count=len(days)-7) for arm in ARMS}
    policy = dict(schema="forecast/v2", candidate=ARMS[0], metric="rmse",
                  samples={}, horizon=86400, baselines={arm: "1" for arm in ARMS[1:]},
                  designs={}, mode="historical_backtest", executor="simulation")
    for arm, lags in zip(ARMS, (range(1, 8), [1], [7])):
        design = dict(learning="cold", features={f"lag{k}": dict(operation="raw", replacement=None)
                                                 for k in lags})
        policy["designs"][arm] = design
        for i, day in enumerate(days):
            key = day["instant"]
            target = day["dteday"] + "T00:00:00Z"
            origin = str(date.fromisoformat(day["dteday"])-timedelta(days=1)) + "T00:00:00Z"
            point = dict(series="rentals", origin=origin, target=target)
            policy["samples"][key] = dict(point, exclude="warmup" if i < 7 else None)
            if i < 7:
                continue
            targets[key] = dict(series="rentals", target=target, observed=target, value=day["cnt"])
            features = {}
            for k in lags:
                row = days[i-k]
                features[f"lag{k}"] = dict(available=row["dteday"]+"T00:00:00Z",
                                           source=row["cnt"], used=row["cnt"],
                                           fitted_through=None, operation="raw")
            value = sum(int(item["used"]) for item in features.values()) / len(features)
            predictions[arm]["rows"][key] = dict(
                point, issued=origin, value=f"{value:.6f}", features=features, horizon=86400,
                state=dict(sha256=digest(design), parent=None, training_cutoff=origin, observations={}))
    return policy, targets, predictions


def independent(days, metric):
    # Reconstruct demand from disjoint components, without reading the forecast export.
    counts = [Decimal(r["casual"]) + Decimal(r["registered"]) for r in days]
    losses = {arm: [] for arm in ARMS}
    for i in range(7, len(days)):
        mean = (sum(counts[i-7:i])/7).quantize(Decimal("0.000001"))
        for arm, pred in zip(ARMS, (mean, counts[i-1], counts[i-7])):
            error = abs(counts[i] - pred)
            losses[arm].append(error**2 if metric == "rmse" else error)
    means = {arm: sum(values)/len(values) for arm, values in losses.items()}
    return {k: float(v.sqrt() if metric == "rmse" else v) for k, v in means.items()}


def study(path):
    days = load(path)
    policy, targets, forecasts = export(days)
    results = {}
    for metric in ("mae", "rmse"):
        policy["metric"] = metric
        report = assess(*map(json.dumps, (policy, targets, forecasts)), expect_policy=digest(policy))
        reference = independent(days, metric)
        for arm, score in reference.items():
            estimate = report["estimates"][arm]
            if estimate["n"] != 724 or not math.isclose(float(estimate["score"]), score, rel_tol=0, abs_tol=1e-10):
                raise ValueError("Metric discrepancy")
        passed = reference[ARMS[0]] <= min(reference[a] for a in ARMS[1:])
        if report["status"] != ("MET" if passed else "FAILED") or report["eligible"] != passed:
            raise ValueError("Decision discrepancy")
        results[metric] = dict(status=report["status"], estimates=report["estimates"],
                               comparisons=report["comparisons"], policy=report["policy_sha256"])
    faults = {}
    for arm in ARMS:
        for fault in ("missing", "shift", "future", "no_transform"):
            edited = json.loads(json.dumps(forecasts))
            rows = edited[arm]["rows"]
            row = rows["8"]
            if fault == "missing":
                del rows["8"]
            elif fault == "shift":
                row["origin"] = row["target"]
            elif fault == "future":
                next(iter(row["features"].values()))["available"] = row["target"]
            else:
                del row["features"]
            report = assess(*map(json.dumps, (policy, targets, edited)), expect_policy=digest(policy))
            if report["status"] != "UNKNOWN" or report["eligible"] or report["comparisons"]:
                raise ValueError(f"Missed {arm} {fault}")
            faults[arm + "/" + fault] = report["issues"]
    return dict(results, faults=faults)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    result = study(args.archive)
    if args.check:
        if result != json.loads(Path(__file__).with_name("forecast-v1.json").read_text()):
            raise SystemExit("Forecast benchmark drift")
        print("Matched forecast study")
    else:
        print(json.dumps(result, sort_keys=True, indent=2))
