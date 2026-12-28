"""Synthetic forecast inventory and separate exports."""
import argparse
import json
from datetime import datetime, timedelta
from pathlib import Path

from trialgate.core import digest


def stamp(i):
    return (datetime(2024, 1, 1) + timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M:%SZ")


def generate():
    policy = dict(schema="forecast/v1", candidate="model", metric="mae", horizon=3600,
                  baselines={"last": "0.9", "seasonal": "1"}, samples={})
    actuals = {}
    forecasts = {name: dict(count=3, rows={}) for name in ("model", "last", "seasonal")}
    for i in range(4):
        key = f"h{i}"
        point = dict(series="power", origin=stamp(i), target=stamp(i+1))
        policy["samples"][key] = dict(point, exclude=None if i else "warmup")
        if i == 0:
            continue
        actuals[key] = dict(series="power", target=stamp(i+1), value=str(i+10))
        for arm, value in zip(forecasts.values(), [i+9.5, i+9, i+8]):
            arm["rows"][key] = dict(point, horizon=3600, value=str(value))
    return policy, actuals, forecasts


def temporal():
    policy, actuals, forecasts = generate()
    policy.update(schema="forecast/v2", mode="historical_backtest", executor="simulator", designs={})
    for arm, payload in forecasts.items():
        policy["designs"][arm] = dict(learning="cold", features={
            "reading": dict(operation="raw", replacement=None)})
        for key, row in payload["rows"].items():
            actuals[key]["observed"] = row["target"]
            row.update(issued=row["origin"],
                       features={"reading": dict(available=row["origin"], operation="raw",
                                                 fitted_through=None, source="10", used="10")},
                       state=dict(sha256=digest([arm, key]), parent=None,
                                  training_cutoff=row["origin"], observations={}))
    return policy, actuals, forecasts


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--temporal", action="store_true")
    args = parser.parse_args()
    args.folder.mkdir(parents=True)
    inputs = temporal() if args.temporal else generate()
    for name, obj in zip(("policy", "actuals", "predictions"), inputs):
        (args.folder / (name + ".json")).write_text(json.dumps(obj, indent=2), encoding="utf8")
    print("Synthetic policy", digest(inputs[0]))
