"""Black-box paired controls against the fixed RC2 detectors."""
import json
import random
from collections import Counter
from fractions import Fraction
from pathlib import Path

from examples import closure_demo, forecast_demo, outcome_demo, source_review
from trialgate import numeric, outcomes, sdk
from trialgate.core import digest

ROOT = Path(__file__).resolve().parents[1]/"examples"


def unreviewed(n=198):
    policy, runs, _ = closure_demo.timed()
    template = policy["items"]["order"]
    policy["items"] = {
        f"job{i}": dict(template, claim=f"Order {i} shipped",
                        goal=dict(template["goal"], subject=f"orders/{i}"))
        for i in range(n)}
    executions = {k: dict(runs["order"], run=k, artifact_sha256=digest(k)) for k in policy["items"]}
    return policy, executions, {}


def challenge(kind, fault, rng):
    if kind.endswith("/weakened_baseline"):
        p, a, f = forecast_demo.generate()
        # The external comparator is perfect in the fault case. Its export
        # has been replaced by inferior values before it reached the verifier.
        external = {k: v["value"] for k, v in a.items()} if fault else {
            k: v["value"] for k, v in f["last"]["rows"].items()}
        authority = json.loads(json.dumps({k: f[k] for k in p["baselines"]}))
        for k, value in external.items():
            authority["last"]["rows"][k]["value"] = value
            f["last"]["rows"][k]["value"] = str(rng.randrange(35, 100)) if fault else value
        if kind.startswith("source/"):
            pin = digest(dict(schema="forecast-source/v1", actuals=a, baselines=authority))
            return source_review.forecast_gate(json.dumps(p), json.dumps(a), json.dumps(f),
                                               policy_pin=digest(p), source_pin=pin)
        return sdk.forecast(p, a, f, expect_policy=digest(p)).gate
    if kind.startswith("forecast/"):
        p, a, f = forecast_demo.temporal()
        key = rng.choice(list(f["model"]["rows"]))
        row = f["model"]["rows"][key]
        if fault:
            if kind == "forecast/missing":
                del f["model"]["rows"][key]
            elif kind == "forecast/window":
                row["target"] = forecast_demo.stamp(9)
            elif kind == "forecast/future":
                row["features"]["reading"]["available"] = forecast_demo.stamp(10)
            elif kind == "forecast/zero":
                row["features"]["reading"].update(source=None, used="0")
            elif kind == "forecast/baseline":
                del f["seasonal"]
        if kind.startswith("source/"):
            pin = digest(dict(schema="forecast-source/v1", actuals=a, baselines=authority))
            return source_review.forecast_gate(json.dumps(p), json.dumps(a), json.dumps(f),
                                               policy_pin=digest(p), source_pin=pin)
        return sdk.forecast(p, a, f, expect_policy=digest(p)).gate
    if kind.startswith("outcome/"):
        p, e, c = outcome_demo.generate()
        item = p["items"]["order"]
        review = c["order"]["monitor"]
        item["goal"]["subject"] = review["observation"]["subject"] = f"orders/{rng.randrange(100000)}"
        if kind == "outcome/timeout":
            item["goal"].update(adapter="tests", expected=["check"])
            review["observation"]["data"] = {"check": "timeout" if fault else "pass"}
        if fault and kind == "outcome/self":
            item["executor"]["id"] = "monitor"
            e["order"]["executor"]["id"] = "monitor"
        if fault and kind == "outcome/missing_source":
            review["observation"]["data"].clear()
        if fault and kind == "outcome/unchanged":
            review["observation"]["data"]["shipped"] = False
        review["binding"] = outcomes.binding(p, "order", e["order"])
        if fault and kind == "outcome/missing_execution":
            e.clear()
            c.clear()
        return sdk.outcome(p, e, c, expect_policy=digest(p), expect_checks=digest(c)).gate
    if kind == "numeric/divergence":
        v = rng.randint(11, 999) if fault else rng.randint(0, 10)
        row = numeric.compare(dict(name="probe", op="affine", shape=[1], dtype="float32"),
                              ["0"], [f"0.{v:03d}"], (Fraction(1, 100), Fraction(0)))
        return {"MATCH": "PASS", "FAILED": "FAIL"}[row["status"]]
    p = json.loads((ROOT/"mae.json").read_text())
    p["name"] = f"control{rng.randrange(100000)}"
    targets = (ROOT/"targets.csv").read_text()
    rows = (ROOT/"predictions.csv").read_text().splitlines()
    pin = sdk.paired_pin(p, targets)
    index = rng.randrange(1, len(rows))
    source = digest(dict(schema="paired-source/v1", targets=targets,
                         rows=sorted(line.split(",")[:5] for line in rows[1:])))
    if fault and kind.endswith("/shared_target"):
        # A faulty source supplied both the answer key and model export
        # before the policy pin was made. The original truth is withheld.
        corrupted = str(rng.randrange(80, 180))
        targets = targets.replace("forecast,a,x,10", "forecast,a,x,"+corrupted)
        rows[1] = f"forecast,a,x,{corrupted},12,{corrupted}"
        pin = sdk.paired_pin(p, targets)
    if fault and kind == "paired/duplicate":
        rows.append(rows[index])
    if fault and kind == "paired/tail":
        rows[index] = rows[index].rsplit(",", 1)[0]+",999"
    if fault and kind == "paired/policy":
        p["tasks"]["forecast"]["rules"]["mean"] = "1"
    if kind.startswith("source/"):
        return source_review.paired_gate(json.dumps(p), targets, "\n".join(rows)+"\n",
                                         policy_pin=pin, source_pin=source)
    result = sdk.paired(p, targets=targets, predictions="\n".join(rows)+"\n", expect_policy=pin)
    if kind == "paired/corruption":
        report = result.report
        if fault:
            report["sha256"] = "0"*64
        return sdk.replay(report, expect_bundle=result.sha256).gate
    return result.gate


EXPECTED = {
    "source/weakened_baseline": "UNKNOWN", "source/shared_target": "UNKNOWN",
    "boundary/weakened_baseline": None, "boundary/shared_target": None,
    "forecast/missing": "UNKNOWN", "forecast/window": "UNKNOWN", "forecast/future": "UNKNOWN",
    "forecast/zero": "UNKNOWN", "forecast/baseline": "UNKNOWN", "outcome/timeout": "UNKNOWN",
    "outcome/self": "UNKNOWN", "outcome/missing_source": "UNKNOWN",
    "outcome/unchanged": "FAIL", "outcome/missing_execution": "UNKNOWN",
    "numeric/divergence": "FAIL", "paired/duplicate": "INVALID", "paired/policy": "INVALID",
    "paired/corruption": "INVALID", "paired/tail": "FAIL"}


def evaluate(seed=172901, pairs=20):
    result = {}
    for kind, expected in EXPECTED.items():
        counts = Counter()
        for i in range(pairs):
            for fault in (False, True):
                try:
                    actual = challenge(kind, fault, random.Random(f"{seed}-{kind}-{i}"))
                except sdk.InputError:
                    actual = "INVALID"
                counts["fault" if fault else "clean", actual] += 1
        # A positive means the workflow refused release, including abstention.
        tn, fn = counts["clean", "PASS"], counts["fault", "PASS"]
        tp, fp = pairs-fn, pairs-tn
        unknown = sum(counts[k, "UNKNOWN"] for k in ("clean", "fault"))
        invalid = sum(counts[k, "INVALID"] for k in ("clean", "fault"))
        result[kind] = dict(tp=tp, tn=tn, fp=fp, fn=fn, precision=tp/(tp+fp) if tp+fp else None,
                            recall=tp/pairs, false_acceptance=fn/pairs, false_rejection=fp/pairs,
                            abstention=unknown/(2*pairs), decision_coverage=1-(unknown+invalid)/(2*pairs),
                            invalid=invalid, expected=expected,
                            matched=tn+counts["fault", expected] if expected else None)
    return result


if __name__ == "__main__":
    table = evaluate()
    print(json.dumps(table, indent=2))
    if any(v["tn"] != 20 or v["matched"] not in (None, 40) for v in table.values()):
        raise SystemExit(1)
