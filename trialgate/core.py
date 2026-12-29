"""Pure data API. All qualification arithmetic uses exact rational numbers."""
import csv
import hashlib
import io
import json
import re
from collections import Counter
from fractions import Fraction
from statistics import median
from math import comb

from .amendments import validate_replacement
from .statistics import mean_delta_interval

VERSION = "1.0.0rc2"
BUNDLE_VERSION = "0.4.0"  # Paired score format is unchanged.
HEADER = "task,unit,arm,score".split(",")
STATS = ("mean", "median", "p90", "max")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def unique(items):
    result = {}
    for key, value in items:
        require(key not in result, f"Duplicate key: {key}")
        result[key] = value
    return result


def parse(text):
    return json.loads(text, object_pairs_hook=unique)


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(obj):
    return hashlib.sha256(canonical(obj).encode()).hexdigest()


def ident(s):
    return isinstance(s, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,95}", s)


def number(s):
    require(isinstance(s, str) and re.fullmatch(r"[0-9]{1,20}(?:\.[0-9]{1,20})?", s),
            "Expected a nonnegative decimal string")
    return Fraction(s)


def validate(p):
    fields = {"schema", "name", "metric", "direction", "baseline", "candidate", "tasks"}
    require(type(p) is dict and set(p) == fields, "Invalid protocol fields")
    require(p["schema"] == "paired/v1" and p["direction"] == "lower", "Unsupported metric contract")
    for key in ("name", "metric", "baseline", "candidate"):
        require(ident(p[key]), f"Invalid {key}")
    require(p["baseline"] != p["candidate"], "Identical arm identifiers")
    require(isinstance(p["tasks"], dict) and p["tasks"], "Expected tasks")
    for task, spec in p["tasks"].items():
        require(ident(task) and type(spec) is dict and set(spec) == {"units", "rules"}, "Invalid task")
        units, rules = spec["units"], spec["rules"]
        require(type(units) is list and units and all(ident(u) for u in units)
                and len(units) == len(set(units)), "Invalid or repeated expected units")
        require(type(rules) is dict and rules, "Missing rules")
        for key, value in rules.items():
            if key == "min_wins":
                require(type(value) is int and 0 <= value <= len(units), "Invalid min_wins")
            else:
                require(key in {*STATS, "ceiling"}, f"Unsupported rule: {key}")
                number(value)


def lock(protocol, targets=None):
    validate(protocol)
    fields = {"protocol": parse(canonical(protocol))}
    if targets is not None:
        from .rescore import inventory

        inventory(protocol, targets)
        fields["targets_sha256"] = hashlib.sha256(targets.encode()).hexdigest()
    return {**fields, "sha256": digest(protocol if targets is None else fields)}


def summarize(values):
    xs = sorted(values)
    return {"mean": sum(xs) / len(xs), "median": median(xs),
            "p90": xs[(9 * len(xs) - 1) // 10], "max": xs[-1]}


def compare(task, spec, records, p):
    pairs = [(u, records[task, u, p["baseline"]], records[task, u, p["candidate"]])
             for u in sorted(spec["units"])]
    a, b = [summarize([row[i] for row in pairs]) for i in (1, 2)]
    wins = sum(y < x for _, x, y in pairs)
    rules = spec["rules"]
    checks = []
    for key, limit in sorted(rules.items()):
        if key == "min_wins":
            actual, bound, op = wins, limit, ">="
        elif key == "ceiling":
            actual, bound, op = b["max"], number(limit), "<="
        else:
            actual, bound, op = b[key], a[key] * number(limit), "<="
        slack = actual - bound if op == ">=" else bound - actual
        checks.append(dict(rule=key, observed=str(actual), op=op, bound=str(bound),
                           slack=str(slack), status="VERIFIED" if slack >= 0 else "FAILED"))
    bad = [u for u, _, y in pairs if "ceiling" in rules and y > number(rules["ceiling"])]
    return dict(task=task, n=len(pairs), wins=wins, ties=sum(x == y for _, x, y in pairs),
                baseline={k: str(v) for k, v in a.items()}, candidate={k: str(v) for k, v in b.items()},
                worst_baseline=[u for u, x, _ in pairs if x == a["max"]],
                worst_candidate=[u for u, _, y in pairs if y == b["max"]],
                above_ceiling=bad if "ceiling" in rules else None, checks=checks,
                pairs=[dict(unit=u, baseline=str(x), candidate=str(y), delta=str(y-x))
                       for u,x,y in sorted(pairs, key=lambda row: row[1]-row[2])])


def read_scores(p, text):
    require(type(text) is str, "Expected CSV text")
    rows = csv.reader(io.StringIO(text, newline=""), strict=True)
    require(next(rows, None) == HEADER, "CSV header must be task,unit,arm,score")
    expected = {(t, u, arm) for t, spec in p["tasks"].items()
                for u in spec["units"] for arm in (p["baseline"], p["candidate"])}
    seen, records, issues = Counter(), {}, []
    for line, row in enumerate(rows, 2):
        require(len(row) == 4, f"Malformed CSV record {line}")
        key = tuple(row[:3])
        seen[key] += 1
        if key not in expected:
            issues.append(f"Unexpected record {line}: {key!r}")
        else:
            try:
                records[key] = number(row[-1])
            except ValueError:
                issues.append(f"Invalid score: {key!r}")
    issues += [f"Duplicate: {k!r}" for k in seen if seen[k] > 1]
    issues += [f"Missing: {k!r}" for k in expected - seen.keys()]
    return records, sorted(issues)


def audit_manifest(manifest, p, scores, locked):
    """Bind declared input identities to the exact CSV and locked policy."""
    fields = {"study", "code", "runtime", "dataset", "policy_sha256", "scores_sha256",
              "units", "reason"}
    require(type(manifest) is dict and set(manifest) == fields, "Invalid evidence manifest")
    for key in ("study", "runtime", "dataset", "code"):
        require(ident(manifest[key]), f"Invalid manifest {key}")
    require(isinstance(manifest["reason"], str) and 0 < len(manifest["reason"].strip()) <= 500,
            "Document the reason for this trial")
    require(manifest["policy_sha256"] == locked["sha256"], "Manifest policy mismatch")
    require(manifest["scores_sha256"] == hashlib.sha256(scores.encode()).hexdigest(),
            "Manifest scores mismatch")
    units = manifest["units"]
    require(type(units) is dict and set(units) == set(p["tasks"]), "Manifest task mismatch")
    for task, mapping in units.items():
        require(type(mapping) is dict and set(mapping) == set(p["tasks"][task]["units"]),
                "Manifest unit mismatch")
        require(all(isinstance(h, str) and re.fullmatch("[0-9a-f]{64}", h)
                    for h in mapping.values()), "Invalid unit SHA-256")
        require(len(set(mapping.values())) == len(mapping), "Duplicate unit content within task")


def fingerprints(manifest):
    return {v for mapping in manifest["units"].values() for v in mapping.values()}


def sign_test(wins, losses):
    """Two-sided exact paired sign test, excluding ties. Descriptive only."""
    n = wins + losses
    if not n or n > 2000:
        return None
    tail = sum(comb(n, k) for k in range(min(wins, losses) + 1))
    return str(min(Fraction(1), Fraction(2 * tail, 2 ** n)))


def assess(locked, scores, mode="verify", parent=None, manifest=None, amendment=None,
           observations=None):
    require(type(locked) is dict and "protocol" in locked, "Missing lock")
    p = locked["protocol"]
    if observations is not None:
        require(type(observations) is dict and set(observations) == {"targets", "predictions"}
                and all(isinstance(v, str) for v in observations.values()), "Malformed observations")
    targets = observations["targets"] if observations is not None else None
    require(lock(p, targets) == locked, "Policy or target inventory mismatch")
    require(mode in ("verify", "explore", "confirm", "amend"), "Unknown mode")
    require((mode == "amend") == (amendment is not None), "Wrong amendment for mode")
    require((mode == "verify") == (parent is None), "Wrong parent for mode")
    prior = set()
    if manifest is not None:
        audit_manifest(manifest, p, scores, locked)
    history_issues = []
    if parent is not None:
        replay(parent)
        require((parent["observations"] is None) == (observations is None),
                "Cannot change observation coverage within a history")
        if mode == "explore":
            require(parent["observations"] == observations, "Exploration changed observations")
        if mode == "amend":
            require(observations is None, "Amendment requires a score-only history")
        require((parent["manifest"] is None) == (manifest is None),
                "Cannot change provenance coverage within a history")
        if manifest is not None:
            prev = parent["manifest"]
            require(prev["study"] == manifest["study"], "Study identifier changed")
            if mode == "explore":
                require(all(prev[k] == manifest[k] for k in ("units", "dataset", "runtime", "code")),
                        "Exploration changed evidence metadata")
            elif mode == "confirm":
                ancestor = parent
                current = fingerprints(manifest)
                while ancestor:
                    if current & fingerprints(ancestor["manifest"]):
                        history_issues.append("Reused unit content under confirmation")
                        break
                    ancestor = ancestor["parent"]
        if parent["decision"]["issues"] and mode != "amend":
            history_issues.append("Parent evidence unresolved")
        q = parent["lock"]["protocol"]
        require(all(p[k] == q[k] for k in ("metric", "baseline", "candidate"))
                and p["tasks"].keys() == q["tasks"].keys(), "Study identity changed")
        prior.update(parent["decision"]["exposed_units"])
        if mode == "explore":
            require(scores == parent["scores"], "Exploration must reuse original evidence")
            require(all(set(p["tasks"][t]["units"]) == set(q["tasks"][t]["units"])
                        for t in q["tasks"]), "Exploration changed cohort")
        if mode == "confirm":
            require(all(p["tasks"][t]["rules"] == q["tasks"][t]["rules"]
                        for t in q["tasks"]), "Confirmation must retain parent rules")
    observed = {u for spec in p["tasks"].values() for u in spec["units"]}
    records, issues = read_scores(p, scores)
    if mode == "amend":
        require(not issues, "Replacement evidence must be complete")
        previous, problems = read_scores(q, parent["scores"])
        validate_replacement(amendment, parent, p, records, previous, problems, manifest)
    if observations is not None:
        from .rescore import audit_predictions

        issues.extend(audit_predictions(locked, observations, records))
    issues.extend(history_issues)
    if mode == "confirm" and prior & observed:
        issues.append("Reused units: " + ", ".join(sorted(prior & observed)))
    results = [] if issues else [compare(t, spec, records, p) for t, spec in sorted(p["tasks"].items())]
    for t in results:
        t["sign_p"] = sign_test(t["wins"], t["n"] - t["ties"] - t["wins"])
        t["worst_delta"] = t["pairs"][0]["delta"]
        t["mean_delta_ci95"] = mean_delta_interval(t["pairs"])
    failed = any(c["status"] == "FAILED" for r in results for c in r["checks"])
    status = "UNKNOWN" if issues else "FAILED" if failed else "VERIFIED"
    decision = dict(status=status, eligible=status == "VERIFIED" and mode in ("verify", "confirm"),
                    exposed_units=sorted(prior | observed), issues=issues, tasks=results,
                    evidence="Recorded scores only", preregistration="UNKNOWN")
    if observations is not None:
        decision["evidence"] = "Prediction audit incomplete" if issues else "Recomputed from predictions"
    decision["provenance"] = "DECLARED" if manifest else "UNAVAILABLE"
    body = dict(version=BUNDLE_VERSION, mode=mode, lock=locked, scores=scores, parent=parent, manifest=manifest,
                amendment=amendment, observations=observations,
                decision=decision)
    return parse(canonical(dict(body, sha256=digest(body))))


def replay(bundle, trusted=None):
    fields = {"version", "mode", "lock", "scores", "parent", "decision", "sha256", "manifest", "amendment", "observations"}
    require(type(bundle) is dict and bundle.get("version") == BUNDLE_VERSION,
            "Unsupported bundle version. Replay with the original verifier.")
    require(type(bundle) is dict and set(bundle) == fields, "Malformed bundle")
    if trusted is not None:
        require(bundle["sha256"] == trusted, "External digest mismatch")
    rebuilt = assess(bundle["lock"], bundle["scores"], bundle["mode"], bundle["parent"],
                     bundle["manifest"], bundle["amendment"], bundle["observations"])
    require(canonical(rebuilt) == canonical(bundle), "Replay mismatch")
    return rebuilt
