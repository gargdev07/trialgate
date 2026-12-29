"""Post-freeze controls for the optional source comparison at 1ef00f6."""
import json
import random
from collections import Counter

from examples.source_review import forecast_gate, paired_gate
from trialgate import sdk


def paired(rng, change):
    units = ["east", "west", "north"]
    p = dict(schema="paired/v1", name="energy", metric="mae", direction="lower",
             baseline="old", candidate="new",
             tasks={"demand": dict(units=units, rules={"mean": "1"})})
    data = []
    for u in units:
        for i in range(rng.randint(2, 19)):
            y = rng.randint(0, 300)
            data.append(["demand", u, f"key{i}", str(y), str(y+5), str(y+1)])
    rng.shuffle(data)

    def targets():
        return "task,unit,sample,target\n"+"".join(",".join(row[:4])+"\n" for row in data)

    authority = sdk.fingerprint(dict(schema="paired-source/v1", targets=targets(),
                                     rows=sorted(row[:5] for row in data)))
    if change:
        row = rng.choice(data)
        row[3] = row[5] = str(int(row[3])+100)
    text = "task,unit,sample,target,baseline,candidate\n"+"".join(
        ",".join(row)+"\n" for row in reversed(data))
    return paired_gate(json.dumps(p), targets(), text, policy_pin=sdk.paired_pin(p, targets()),
                       source_pin=authority)


def forecast(rng, change):
    arms = ("candidate", "recent", "weekly", "seasonal")
    p = dict(schema="forecast/v1", candidate=arms[0], metric="mae", horizon=3600,
             baselines={name: "1" for name in arms[1:]}, samples={})
    n = rng.randint(5, 20)
    forecasts = {arm: dict(count=n, rows={}) for arm in arms}
    actuals = {}
    for i in range(n):
        key = f"t{i}"
        base = dict(series="traffic", origin=f"2026-02-20T{i:02d}:00:00Z",
                    target=f"2026-02-20T{i+1:02d}:00:00Z")
        p["samples"][key] = dict(base, exclude=None)
        y = rng.randint(10, 1000)
        actuals[key] = dict(series="traffic", target=base["target"], value=str(y))
        for j, arm in enumerate(arms):
            forecasts[arm]["rows"][key] = dict(base, horizon=3600, value=str(y+j+1))
    pin = sdk.fingerprint(dict(schema="forecast-source/v1", actuals=actuals,
                               baselines={arm: forecasts[arm] for arm in arms[1:]}))
    if change:
        name = rng.choice(arms[1:])
        forecasts[name]["rows"][rng.choice(list(actuals))]["value"] = "9999"
    return forecast_gate(json.dumps(p), json.dumps(actuals), json.dumps(forecasts),
                         policy_pin=sdk.fingerprint(p), source_pin=pin)


if __name__ == "__main__":
    for control in (paired, forecast):
        results = Counter((fault, control(random.Random(seed), fault))
                          for seed in range(81501, 81551) for fault in (False, True))
        print(control.__name__, results)
        if results != {(False, "PASS"): 50, (True, "UNKNOWN"): 50}:
            raise SystemExit(1)
