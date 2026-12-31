"""Command line entry point for TrialGate."""
import argparse
import csv
import json
import sys
from decimal import Decimal, localcontext
from fractions import Fraction
from html import escape
from pathlib import Path

from .core import VERSION, assess, lock, parse, replay, require
from .interpretation import print_summary
from .rescore import rescore
from .diagnostics import inspect_splits


def read(path):
    with Path(path).open("rb") as stream:
        raw = stream.read(16_000_001)
    require(len(raw) <= 16_000_000, "Input exceeds 16 MB")
    return raw.decode("utf-8-sig")


def display(ratio):
    f = Fraction(ratio)
    with localcontext() as ctx:
        ctx.prec = 12
        return str(Decimal(f.numerator) / Decimal(f.denominator))


def render(bundle):
    d, p = bundle["decision"], bundle["lock"]["protocol"]
    title = f'{bundle["mode"].upper()} / {d["status"]}'
    def table(head, rows):
        def row(items, tag):
            return "<tr>" + "".join(f"<{tag}>{escape(str(x))}</{tag}>" for x in items) + "</tr>"
        return "<table>" + row(head,"th") + "".join(row(r,"td") for r in rows) + "</table>"
    out = ["""<!doctype html><html lang=en><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1"><title>TrialGate | Evaluation review</title>
<style>body{font:16px/1.55 system-ui;margin:4% auto;padding:0 5%;max-width:850px;color:#183045}
header{border-top:5px solid #207967;padding-top:20px}h1{font-size:2.1rem;margin:.2em 0}
h2{margin-top:2em}table{border-collapse:collapse;font-variant-numeric:tabular-nums;width:100%;font-size:.9rem}
td,th{padding:9px;text-align:left;border-bottom:1px solid #d8e3e6}th{background:#eef5f5}
details,footer{margin-top:22px}summary{cursor:pointer;color:#116a61}code,body{overflow-wrap:anywhere}
footer{font-size:.85rem;color:#456}</style><header>TrialGate &nbsp; / &nbsp; Recorded scores</header>""",
           f'<h1>{title}</h1><p>{escape(p["name"])} &middot; {p["metric"]} &middot; lower is better</p>',
           "<strong>" + ("Meets recorded rules" if d["eligible"] else "Cannot qualify") + "</strong>"]
    out.append(f"<p>Provenance &middot; {d['provenance']} &middot; Protocol timing &middot; UNKNOWN</p>")
    out.append(f"<p>Evidence &middot; {escape(d['evidence'])}</p>")
    if bundle["observations"] is not None:
        out.append(f'<p>Target inventory &middot; <code>{bundle["lock"]["targets_sha256"]}</code></p>')
    if bundle["manifest"]:
        m = bundle["manifest"]
        out.append(table(["Evidence", "Declared value"], [[k,m[k]] for k in
                         ("study","code","runtime","dataset","reason","scores_sha256")]))
    if bundle["amendment"]:
        out.append("<h2>Proposed replacement</h2><p>Independent confirmation required.</p>")
        out.append(table(["Field", "Declaration"], sorted(bundle["amendment"].items())))
    if bundle["parent"]:
        parent = bundle["parent"]
        out.append(f'<p>Prior decision &middot; {parent["mode"]} / {parent["decision"]["status"]} &middot; <code>{parent["sha256"]}</code></p>')
    out.extend("<p>"+escape(msg)+"</p>" for msg in d["issues"])
    for t in d["tasks"]:
        out.append(f'<h2>{t["task"]}</h2><p>{t["wins"]} of {t["n"]} paired wins &middot; {t["ties"]} ties</p>')
        prob = display(t["sign_p"]) if t["sign_p"] else "unavailable"
        out.append(f'<p>Maximum candidate minus baseline &middot; {display(t["worst_delta"])} at {t["pairs"][0]["unit"]}'
                   f' &middot; Two-sided sign test p = {prob} (ties excluded, descriptive only)</p>')
        ci = t["mean_delta_ci95"]
        if ci:
            out.append(f'<p>Mean change, paired 95% bootstrap interval '
                       f'[{display(ci["lower"])}, {display(ci["upper"])}] '
                       '(candidate minus baseline). Assumes independent pairs. Descriptive only.</p>')
        out.append(table(["Statistic","Baseline","Candidate"], [
            [k,display(t["baseline"][k]),display(t["candidate"][k])]
            for k in ("mean","median","p90","max")]))
        out.append(table(["Rule","Observed","Required","Slack","Result"],
                         [[c["rule"],display(c["observed"]),c["op"]+" "+display(c["bound"]),
                           display(c["slack"]),c["status"]] for c in t["checks"]]))
        out.append("<p>Worst baseline units &middot; "+", ".join(t["worst_baseline"])+"<br>Worst candidate units &middot; "+", ".join(t["worst_candidate"])+"</p>")
        if t["above_ceiling"] is not None:
            out.append(f'<p>Above ceiling &middot; {len(t["above_ceiling"])} &nbsp; {", ".join(t["above_ceiling"])}</p>')
        out.append("<details><summary>All pairs, largest deterioration first</summary>"+table(
            ["Unit",p["baseline"],p["candidate"],"Change"],
            [[r["unit"],display(r["baseline"]),display(r["candidate"]),display(r["delta"])] for r in t["pairs"]])+"</details>")
    out.append(f"""<footer>Negative slack means the rule failed. Display rounded to 12 significant digits.
Comparisons use exact fractions. Protocol timing and independence are unverified.
No models were rerun.<p>Protocol &middot; <code>{bundle["lock"]["sha256"]}</code></p>
<p>Bundle &middot; <code>{bundle["sha256"]}</code></p></footer></html>""")
    return "\n".join(out)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="trialgate", description="Audit ML evaluation evidence offline.",
                                     epilog="Start with lock then verify for paired scores. Use inspect for "
                                            "classification, forecast for time series, outcome for agents, "
                                            "calibrate for graders or numeric for tensors. Run trialgate COMMAND "
                                            "--help for inputs. Examples at github.com/gargdev07/trialgate")
    parser.add_argument("--version", action="version", version=f"TrialGate {VERSION}")
    descriptions = {
        "inspect": "Check classification splits, metadata and stress predictions",
        "lock": "Validate and fingerprint a protocol",
        "verify": "Evaluate paired score records",
        "rescore": "Compute MAE or MSE from paired predictions",
        "explore": "Evaluate an alternative rule without qualification",
        "amend": "Record one proposed replacement for a jointly invalid pair",
        "confirm": "Check revised rules on a fresh cohort",
        "replay": "Reconstruct the decision history",
    }
    cmds = parser.add_subparsers(dest="cmd", required=True)
    subgroups = cmds.add_parser("subgroups", help="Check paired metrics across declared CSV groups")
    subgroups.add_argument("plan")
    subgroups.add_argument("csv")
    subgroups.add_argument("--expect-plan", required=True)
    subgroups.add_argument("-o", "--out", required=True)
    images = cmds.add_parser("images", help="Review paired image predictions against a frozen plan")
    images.add_argument("plan")
    images.add_argument("csv")
    images.add_argument("--expect-plan", required=True)
    images.add_argument("-o", "--out", required=True)
    historical = cmds.add_parser("retrospective", help="Recompute descriptive CSV errors without a timing claim")
    historical.add_argument("csv")
    historical.add_argument("--rolling-five", action="store_true",
                            help="Check the clipped mean of five prior player observations")
    historical.add_argument("--player-gameweek", action="store_true",
                            help="Map player or player_id, gameweek, prediction, actual and baseline")
    historical.add_argument("-o", "--out", required=True, help="New private JSON report")
    stream = cmds.add_parser("stream", help="Bind sorted targets or verify sorted paired predictions")
    stream.add_argument("policy")
    stream.add_argument("targets")
    stream.add_argument("predictions", nargs="?")
    stream.add_argument("--expect-policy")
    stream.add_argument("--expect-report")
    stream.add_argument("-o", "--out", help="New compact JSON report file")
    pipeline = cmds.add_parser("ci", help="Run a pinned audit plan and emit sanitized CI reports")
    pipeline.add_argument("plan", help="Trusted ci/v1 JSON plan")
    pipeline.add_argument("--expect-plan", required=True, help="Externally stored canonical plan digest")
    pipeline.add_argument("-o", "--out", help="New report directory for JSON, Markdown and JUnit XML")
    pipeline.add_argument("--github", action="store_true", help="Append job summary and step outputs")
    calibration = cmds.add_parser("calibrate", help="Measure grader errors and decision drift")
    calibration.add_argument("suite", help="Known positive and negative cases JSON")
    calibration.add_argument("runs", help="Grader snapshots JSON")
    calibration.add_argument("--expect-suite", required=True, help="Trusted labeled suite digest")
    calibration.add_argument("--expect-runs", required=True, help="Trusted grader export digest")
    calibration.add_argument("-o", "--out", required=True, help="New calibration report")
    route = cmds.add_parser("routing", help="Audit deterministic escalation and grader preflight")
    for field in ("policy", "source", "rules", "evidence"):
        route.add_argument(field)
        route.add_argument("--expect-" + field, required=True)
    route.add_argument("-o", "--out", required=True)
    coverage = cmds.add_parser("coverage", help="Reconcile work, routing and verified outcomes")
    for field in ("policy", "executions", "checks", "source", "routes"):
        coverage.add_argument(field)
        if field != "executions":
            coverage.add_argument("--expect-" + field, required=True)
    coverage.add_argument("--as-of", required=True)
    coverage.add_argument("-o", "--out", required=True)
    outcome = cmds.add_parser("outcome", help="Verify agent outcomes against independent observations")
    outcome.add_argument("policy", help="Work inventory and task contracts JSON")
    outcome.add_argument("executions", help="Execution evidence JSON")
    outcome.add_argument("checks", help="Independent verification records JSON")
    outcome.add_argument("--as-of", help="UTC snapshot required by outcome/v2")
    outcome.add_argument("--expect-policy", help="Trusted policy digest")
    outcome.add_argument("--expect-checks", help="Trusted verifier export digest")
    target = outcome.add_mutually_exclusive_group(required=True)
    target.add_argument("-o", "--out", help="New receipt report")
    target.add_argument("--replay", help="Recheck prior report")
    forecast = cmds.add_parser("forecast", help="Audit aligned forecasts against mandatory baselines")
    forecast.add_argument("policy", help="Locked forecast inventory and thresholds JSON")
    forecast.add_argument("actuals", help="Independent actuals JSON keyed by sample ID")
    forecast.add_argument("predictions", help="Named arms with declared counts and forecasts JSON")
    forecast.add_argument("--expect-policy", help="Externally retained policy digest required for eligibility")
    forecast.add_argument("--receipt", help="Independent prospective evidence JSON")
    forecast.add_argument("--expect-receipt", help="Separately trusted receipt digest")
    output = forecast.add_mutually_exclusive_group(required=True)
    output.add_argument("-o", "--out", help="New JSON report path")
    output.add_argument("--replay", help="Recompute and compare a saved report")
    numeric = cmds.add_parser("numeric", help="Compare or replay ordered inference tensors")
    numeric.add_argument("policy", help="Tolerance and operation policy JSON")
    numeric.add_argument("reference", help="Ordered reference tensor export JSON")
    numeric.add_argument("candidate", help="Ordered candidate tensor export JSON")
    numeric.add_argument("--expect-policy", help="Trusted canonical policy digest")
    destination = numeric.add_mutually_exclusive_group(required=True)
    destination.add_argument("-o", "--out", help="New JSON report file")
    destination.add_argument("--replay", metavar="REPORT", help="Recompute and check a saved report")
    for name, args in {"inspect": ["inventory", "predictions", "policy"],
                       "lock":["policy"],"verify":["lock","scores"],"explore":["parent","lock"],
                       "amend":["parent","lock","scores","change"],
                       "rescore":["lock","predictions"],
                       "confirm":["parent","lock","scores"],"replay":["bundle"]}.items():
        sub = cmds.add_parser(name, help=descriptions[name], description=descriptions[name])
        inputs = {
            "policy": "Diagnostic thresholds JSON" if name == "inspect" else "Proposed protocol JSON",
            "inventory": "Train and test inventory CSV",
            "predictions": "Clean and degraded labels CSV" if name == "inspect" else "Paired predictions CSV",
            "lock": "Protocol JSON produced by lock", "scores": "Paired task,unit,arm,score CSV",
            "parent": "Previous bundle.json", "bundle": "Saved bundle.json",
            "change": "Amendment declaration JSON",
        }
        for arg in args:
            sub.add_argument(arg, help=inputs[arg])
        if name == "inspect":
            modes = sub.add_mutually_exclusive_group()
            modes.add_argument("--features", metavar="CSV",
                               help="Group sign tests with Holm correction for typed metadata")
            modes.add_argument("--metadata-groups", action="store_true",
                               help="Exact binary test assuming independent exchangeable groups")
            modes.add_argument("--metadata-iid", type=int, metavar="SEED",
                             help="Assume iid test rows and exchangeable null labels for exploratory inference")
            sub.add_argument("--joint", metavar="A,B", help="Cross 2-4 fields in --features")
            sub.add_argument("--reliance", metavar="JSON", help="Check joint permutation predictions")
            sub.add_argument("--probe", metavar="JSON", help="Check matched probability interventions")
            sub.add_argument("--class-report", action="store_true", help="Class metrics and group intervals")
            sub.add_argument("--ordinal", metavar="A,B,C", help="Ordered labels for quadratic kappa")
            sub.add_argument("--radius", type=int, choices=(1, 2), default=1, help="Vector L1 radius")
            sub.add_argument("--vectors", help="Check byte vectors within the requested L1 radius")
        if name in ("lock", "verify", "confirm", "rescore"):
            sub.add_argument("--targets", help="Independent target CSV bound to the policy")
        if name in ("verify", "confirm"):
            sub.add_argument("--predictions", help="Prediction CSV to audit against --targets")
        if name in ("verify", "explore", "confirm", "amend"):
            sub.add_argument("--manifest", help="Evidence manifest JSON")
            sub.add_argument("--expect-policy", help="Trusted policy digest")
        if name in ("explore", "confirm", "amend"):
            sub.add_argument("--expect-parent", help="Trusted parent bundle digest")
        if name not in ("lock", "rescore", "inspect"):
            sub.add_argument("--strict", action="store_true",
                             help="Require external pins and declared provenance")
        if name == "replay":
            sub.add_argument("--expect", help="Trusted bundle digest")
        else:
            output = "New output file" if name in ("inspect", "lock", "rescore") else "New review directory"
            sub.add_argument("-o", "--out", required=True, help=output)
    a = parser.parse_args(argv)
    try:
        if a.cmd == "subgroups":
            from .subgroups import audit
            with Path(a.csv).open("rb") as stream:
                report = audit(stream.read(16_000_001), read(a.plan), expect_plan=a.expect_plan).report
            with Path(a.out).open("x", encoding="utf8", newline="\n") as dest:
                json.dump(report, dest, sort_keys=True, separators=(",", ":"))
            overall = report["overall"]
            print("UNKNOWN", overall["complete"], "of", overall["submitted"], "complete pairs.",
                  report["reversals"], "observed reversals. Diagnostic only.")
            return 2
        if a.cmd == "images":
            from .image_review import review
            with Path(a.csv).open("rb") as stream:
                report = review(stream.read(16_000_001), parse(read(a.plan)), expect_plan=a.expect_plan)
            with Path(a.out).open("x", encoding="utf8", newline="\n") as dest:
                json.dump(report, dest, sort_keys=True, separators=(",", ":"))
            print("UNKNOWN", report["images"], "matched images. Diagnostic only.")
            return 2
        if a.cmd == "routing":
            from .routing import audit
            result = audit(read(a.policy), read(a.source), read(a.rules), read(a.evidence),
                           expect_policy=a.expect_policy, expect_source=a.expect_source,
                           expect_rules=a.expect_rules, expect_evidence=a.expect_evidence)
            with Path(a.out).open("x", encoding="utf8", newline="\n") as dest:
                json.dump(result.report, dest, sort_keys=True, separators=(",", ":"))
            print(result.status, "Coverage", result.report["coverage"])
            return {"PASS": 0, "FAIL": 1, "UNKNOWN": 2}[result.gate]
        if a.cmd == "retrospective":
            from .retrospective import audit, player_gameweek
            require(not a.rolling_five or a.player_gameweek, "--rolling-five needs --player-gameweek")
            if a.player_gameweek:
                with Path(a.csv).open("rb") as source:
                    result = player_gameweek(source.read(16_000_001), rolling_five=a.rolling_five)
            else:
                result = audit(read(a.csv))
            report = result.report
            with Path(a.out).open("x", encoding="utf8", newline="\n") as dest:
                json.dump(report, dest, sort_keys=True, separators=(",", ":"))
            print("Historical export only. UNKNOWN. Complete rows",
                  report["complete_cases"]["count"], "of", report["submitted"])
            print("Review missing values, timing declarations and coverage in the private report.")
            return 2
        if a.cmd == "stream":
            from . import streaming
            from .ci import CODES, read_file
            policy = read_file(Path(a.policy))
            if a.predictions is None:
                if any(x is not None for x in (a.expect_policy, a.expect_report, a.out)):
                    raise ValueError("Pin generation accepts only policy and targets")
                print(streaming.paired_pin(policy, a.targets))
                return 0
            result = streaming.paired(policy, a.targets, a.predictions,
                                      expect_policy=a.expect_policy, expect_report=a.expect_report)
            if a.out:
                with open(a.out, "x", encoding="utf8", newline="\n") as dest:
                    dest.write(json.dumps(result.report, sort_keys=True, separators=(",", ":")) + "\n")
            print("Stream", result.gate, result.sha256)
            return CODES[result.gate]
        targets = read(a.targets) if getattr(a, "targets", None) is not None else None
        if a.cmd == "ci":
            from .ci import run

            return run(a.plan, a.expect_plan, a.out, a.github)
        if a.cmd == "calibrate":
            from . import calibration as grader

            report = grader.assess(read(a.suite), read(a.runs), expect_suite=a.expect_suite,
                                   expect_runs=a.expect_runs)
            text = json.dumps(report, indent=2, sort_keys=True)
            require(len(text) <= 16_000_000, "Calibration report exceeds 16 MB")
            with Path(a.out).open("x", encoding="utf8", newline="\n") as stream:
                stream.write(text)
            current = report["current"]
            print("Calibration", report["status"], "decided", current["decisions"], "of", report["total"])
            for key in ("false_acceptance", "false_rejection"):
                print(key, current[key]["wrong"], "of", current[key]["total"])
            if "drift" in report:
                print("Changed", len(report["drift"]["changed"]), "conflicts", len(report["drift"]["conflicts"]))
            return {"MATCH": 0, "ERRORS": 1, "INCOMPLETE": 2}[report["status"]]
        if a.cmd == "coverage":
            from .coverage import audit
            result = audit(read(a.policy), read(a.executions), read(a.checks),
                           read(a.source), read(a.routes), as_of=a.as_of,
                           expect_policy=a.expect_policy, expect_checks=a.expect_checks,
                           expect_source=a.expect_source, expect_routes=a.expect_routes)
            report = result.report
            with Path(a.out).open("x", encoding="utf8", newline="\n") as dest:
                json.dump(report, dest, sort_keys=True, separators=(",", ":"))
            count = report["counts"]
            passed, verified = count["confirmed"], count["verified"]
            rate = f"{passed / verified:.2%}" if verified else "undefined"
            print(result.status, "Verdict pass", f"{passed}/{verified}", rate,
                  "Verified", f"{verified}/{report['expected']}", f"{verified / report['expected']:.2%}",
                  "Unrouted", len(report["gaps"]["unrouted"]))
            return {"PASS": 0, "FAIL": 1, "UNKNOWN": 2}[result.gate]
        if a.cmd == "outcome":
            from . import outcomes

            inputs = read(a.policy), read(a.executions), read(a.checks)
            options = dict(expect_policy=a.expect_policy, expect_checks=a.expect_checks, as_of=a.as_of)
            if a.replay is not None:
                report = outcomes.replay(*inputs, read(a.replay), **options)
                print("Outcome replay matched", report["sha256"])
            else:
                report = outcomes.assess(*inputs, **options)
                text = json.dumps(report, indent=2, sort_keys=True)
                require(len(text) <= 16_000_000, "Outcome report exceeds 16 MB")
                with Path(a.out).open("x", encoding="utf8", newline="\n") as stream:
                    stream.write(text)
            print("Outcome", report["status"], "pinned", report["pinned"])
            if "summary" in report:
                summary = report["summary"]
                print("Closure", summary["closure"], "coverage", summary["coverage"],
                      "disagreements", summary["disagreements"])
            for key, row in report["receipts"].items():
                print(key, row["decision"], row["level"], *row["unresolved"])
            return {"CONFIRMED": 0, "REFUTED": 1, "UNKNOWN": 2}[report["status"]]
        if a.cmd == "forecast":
            from . import forecast as audit

            inputs = read(a.policy), read(a.actuals), read(a.predictions)
            options = dict(expect_policy=a.expect_policy, receipt=read(a.receipt) if a.receipt else None,
                           expect_receipt=a.expect_receipt)
            if a.replay is not None:
                report = audit.replay(*inputs, read(a.replay), **options)
                print("Forecast replay matched", report["sha256"])
            else:
                report = audit.assess(*inputs, **options)
                text = json.dumps(report, sort_keys=True, indent=2)
                require(len(text) <= 16_000_000, "Forecast report exceeds 16 MB")
                with Path(a.out).open("x", encoding="utf8", newline="\n") as stream:
                    stream.write(text)
            print("Policy", report["policy_sha256"], "pinned" if report["pinned"] else "unpinned")
            print("Forecast", report["status"], report["evidence"], "eligible", report["eligible"])
            for arm, item in report["coverage"].items():
                print(arm, "matched", item["matched"], "of", report["expected"],
                      report["metric"], report["estimates"].get(arm, {}).get("score", "unavailable"))
            if "temporal" in report:
                for arm, counts in report["temporal"]["arms"].items():
                    print(arm, "timing checked", counts["checked"], "of", report["expected"],
                          "| repeated training observations", counts["repeated_observations"],
                          "| imputed", counts["imputed"], "| zero fills", counts["zero_fills"])
                for arm, failures in report["temporal"]["unresolved"].items():
                    key = min(failures)
                    print(arm, "unresolved example", key, *failures[key])
            for arm, item in report["comparisons"].items():
                print("Against", arm, "relative reduction", item["relative_reduction"],
                      "meets bound", item["meets_bound"])
            for issue in report["issues"]:
                print("Issue", issue)
            return 0 if report["eligible"] else 1 if report["status"] == "FAILED" else 2
        if a.cmd == "numeric":
            from . import numeric as verifier

            inputs = read(a.policy), read(a.reference), read(a.candidate)
            if a.replay is not None:
                report = verifier.replay(*inputs, read(a.replay), expect_policy=a.expect_policy)
                print("Numerical replay matched", report["sha256"])
            else:
                report = verifier.assess(*inputs, expect_policy=a.expect_policy)
                text = json.dumps(report, sort_keys=True, indent=2)
                require(len(text) <= verifier.MAX_BYTES, "Numerical report exceeds 16 MB")
                with Path(a.out).open("x", encoding="utf8", newline="\n") as stream:
                    stream.write(text)
            print("Policy", report["policy_sha256"], "pinned" if a.expect_policy else "unpinned")
            print(report["status"], "compared", report["compared"], "mismatches", report["mismatches"])
            checks = report["checks"]
            evaluated = sum(check["status"] != "UNKNOWN" for check in checks)
            print("Tensor checks evaluated", evaluated, "of", len(checks))
            first = report["first_mismatch"]
            if first:
                print("First mismatch", first["name"], first["index"], first["issue"])
            for issue in report["reasons"]:
                print("Unknown", issue)
            return {"MATCH": 0, "FAILED": 1, "UNKNOWN": 2}[report["status"]]
        if a.cmd == "inspect":
            report = inspect_splits(read(a.inventory), read(a.predictions), read(a.policy),
                                    read(a.vectors) if a.vectors else None, metadata_iid=a.metadata_iid,
                                    metadata_groups=a.metadata_groups,
                                    features=read(a.features) if a.features is not None else None,
                                    joint=a.joint.split(",") if a.joint is not None else None,
                                    reliance=read(a.reliance) if a.reliance is not None else None,
                                    probe=read(a.probe) if a.probe is not None else None,
                                    class_report=a.class_report, radius=a.radius,
                                    ordinal=a.ordinal.split(",") if a.ordinal is not None else None)
            data = json.dumps(report, indent=2, sort_keys=True)
            require(len(data) <= 16_000_000, "Diagnostic report exceeds 16 MB")
            with Path(a.out).open("x", encoding="utf8", newline="\n") as stream:
                stream.write(data)
            print("INSPECT", report["status"], "| report", a.out)
            print_summary(report["interpretation"])
            if "overall" in report:
                overall = report["overall"]
                print("Accuracy", overall["clean"], "after stress", overall["degraded"])
            print("Metadata lift", report["metadata"]["lift"])
            if "feature_tests" in report:
                family = report["feature_tests"]
                print("Exploratory features", family["status"], *family["reasons"])
                for name, result in family["fields"].items():
                    if result["reasons"]:
                        print(name, "UNKNOWN", *result["reasons"])
                    else:
                        print(name, "lift", result["lift"], "Holm p", result["adjusted_p"],
                              "signal", result["signal"])
            if "classification" in report:
                details = report["classification"]
                for arm in ("clean", "degraded"):
                    if arm in details:
                        print(arm, "balanced accuracy", details[arm]["balanced_accuracy"])
            if "probe" in report:
                probe = report["probe"]
                print("Probability probe", probe["status"], "eligible", probe["eligible"],
                      "of", probe["rows"], *probe["reasons"])
                for mode in ("global", "matched"):
                    if mode in probe:
                        print(mode, "drop", probe[mode]["drop"], "Brier increase",
                              probe[mode]["brier_increase"], "mean TV", probe[mode]["mean_tv"])
            if "reliance" in report:
                sensitivity = report["reliance"]
                if sensitivity["reasons"]:
                    print("Reliance UNKNOWN", *sensitivity["reasons"])
                else:
                    print("Permutation mean drop", sensitivity["mean_drop"],
                          "flip rate", sensitivity["flip_rate"])
            if a.metadata_groups and "lift" in report["metadata_test"]:
                print("Group-weighted metadata lift", report["metadata_test"]["lift"])
            if "metadata_test" in report:
                test = report["metadata_test"]
                if test["reasons"]:
                    print("Exploratory metadata UNKNOWN", ", ".join(test["reasons"]))
                else:
                    print("Exploratory metadata p", test["p"], "signal", test["signal"])
            for field, shared in report["overlaps"].items():
                print("Overlap", field, len(shared))
            return {"CLEAR": 0, "REVIEW": 1, "OVERLAP": 1, "UNKNOWN": 2}[report["status"]]
        if a.cmd == "rescore":
            data = rescore(parse(read(a.lock)), read(a.predictions), targets)
            with Path(a.out).open("x", encoding="utf8", newline="") as f:
                f.write(data)
            print("Recomputed scores", a.out)
            return 0
        if a.cmd == "replay":
            require(not a.strict or a.expect, "Strict replay requires --expect")
            b = replay(parse(read(a.bundle)), a.expect)
            require(not a.strict or b["manifest"], "Strict replay requires a manifest")
            print("Replay matched", b["sha256"])
        else:
            if a.cmd == "lock":
                obj = lock(parse(read(a.policy)), targets)
            else:
                parent = parse(read(a.parent)) if a.cmd != "verify" else None
                if a.cmd != "verify":
                    require(type(parent) is dict and "scores" in parent, "Malformed parent")
                scores = parent["scores"] if a.cmd == "explore" else read(a.scores)
                locked = parse(read(a.lock))
                require(not a.strict or (a.expect_policy and a.manifest),
                        "Strict evaluation requires --expect-policy and --manifest")
                if a.expect_policy is not None:
                    require(type(locked) is dict and locked.get("sha256") == a.expect_policy,
                            "External policy digest mismatch")
                if parent is not None:
                    require(not a.strict or a.expect_parent, "Strict history requires --expect-parent")
                    if a.expect_parent is not None:
                        replay(parent, a.expect_parent)
                manifest = parse(read(a.manifest)) if a.manifest else None
                require(not a.strict or manifest is not None, "Missing evidence manifest")
                change = parse(read(a.change)) if a.cmd == "amend" else None
                observations = None
                if a.cmd == "explore":
                    observations = parent.get("observations")
                if a.cmd in ("verify", "confirm"):
                    require((targets is None) == (a.predictions is None),
                            "Provide both --targets and --predictions for a prediction audit")
                    if targets is not None:
                        observations = {"targets": targets, "predictions": read(a.predictions)}
                obj = assess(locked, scores, a.cmd, parent, manifest, change, observations)
            data = json.dumps(obj, indent=2, sort_keys=True, allow_nan=False)
            require(len(data) <= 16_000_000, "Output exceeds replay size limit")
            if a.cmd == "lock":
                with Path(a.out).open("x",encoding="utf8",newline="\n") as f:
                    f.write(data)
                print("Locked",obj["sha256"])
                return 0
            b = obj
            folder = Path(a.out)
            folder.mkdir(parents=True, exist_ok=False)
            (folder/"bundle.json").write_text(data,encoding="utf8",newline="\n")
            (folder/"report.html").write_text(render(b),encoding="utf8")
            print(folder/"report.html",b["sha256"])
        d = b["decision"]
        print("Evidence", d["evidence"])
        print(b["mode"].upper(),d["status"],"| provenance", d["provenance"],
              "| eligible", d["eligible"])
        expected = sum(len(task["units"]) for task in b["lock"]["protocol"]["tasks"].values())
        print("Pairs evaluated", sum(task["n"] for task in d["tasks"]), "of", expected)
        for error in d["issues"]:
            print(error)
        for task in d["tasks"]:
            for c in task["checks"]:
                if c["status"] == "FAILED":
                    print(task["task"],c["rule"],"missed by", display(-Fraction(c["slack"])))
        if d["eligible"]:
            return 0
        return 2 if b["mode"] in ("explore", "amend") or d["status"] == "UNKNOWN" else 1
    except (ValueError, OSError, TypeError, csv.Error, RecursionError) as err:
        print("Error:",err,file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
