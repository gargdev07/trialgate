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
    parser = argparse.ArgumentParser(prog="trialgate", description="Audit paired model experiments offline.")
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
    numeric = cmds.add_parser("numeric", help="Compare or replay ordered inference tensors")
    numeric.add_argument("policy")
    numeric.add_argument("reference")
    numeric.add_argument("candidate")
    numeric.add_argument("--expect-policy", help="Trusted canonical policy digest")
    destination = numeric.add_mutually_exclusive_group(required=True)
    destination.add_argument("-o", "--out")
    destination.add_argument("--replay", metavar="REPORT")
    for name, args in {"inspect": ["inventory", "predictions", "policy"],
                       "lock":["policy"],"verify":["lock","scores"],"explore":["parent","lock"],
                       "amend":["parent","lock","scores","change"],
                       "rescore":["lock","predictions"],
                       "confirm":["parent","lock","scores"],"replay":["bundle"]}.items():
        sub = cmds.add_parser(name, help=descriptions[name], description=descriptions[name])
        for arg in args:
            sub.add_argument(arg)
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
            sub.add_argument("--manifest")
            sub.add_argument("--expect-policy")
        if name in ("explore", "confirm", "amend"):
            sub.add_argument("--expect-parent")
        if name not in ("lock", "rescore", "inspect"):
            sub.add_argument("--strict", action="store_true",
                             help="Require external pins and declared provenance")
        if name == "replay":
            sub.add_argument("--expect")
        else:
            sub.add_argument("-o","--out",required=True)
    a = parser.parse_args(argv)
    try:
        targets = read(a.targets) if getattr(a, "targets", None) is not None else None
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
            for warning in report["warnings"]:
                print("Review", warning)
            for issue in report["unknown"]:
                print("Unknown", issue)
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
