"""Command line entry point for SeedVerdict."""
import argparse
import csv
import json
import sys
from decimal import Decimal, localcontext
from fractions import Fraction
from html import escape
from pathlib import Path

from .core import assess, lock, parse, replay, require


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
<meta name=viewport content="width=device-width,initial-scale=1"><title>Evaluation review</title>
<style>body{font:16px/1.55 system-ui;margin:4% auto;padding:0 5%;max-width:850px;color:#183045}
header{border-top:5px solid #207967;padding-top:20px}h1{font-size:2.1rem;margin:.2em 0}
h2{margin-top:2em}table{border-collapse:collapse;font-variant-numeric:tabular-nums;width:100%;font-size:.9rem}
td,th{padding:9px;text-align:left;border-bottom:1px solid #d8e3e6}th{background:#eef5f5}
details,footer{margin-top:22px}summary{cursor:pointer;color:#116a61}code,body{overflow-wrap:anywhere}
footer{font-size:.85rem;color:#456}</style><header>SeedVerdict &nbsp; / &nbsp; Recorded scores</header>""",
           f'<h1>{title}</h1><p>{escape(p["name"])} · {p["metric"]} · lower is better</p>',
           "<strong>" + ("Meets recorded rules" if d["eligible"] else "Cannot qualify") + "</strong>"]
    out.append(f"<p>Provenance · {d['provenance']} · Protocol timing · UNKNOWN</p>")
    if bundle["manifest"]:
        m = bundle["manifest"]
        out.append(table(["Evidence", "Declared value"], [[k,m[k]] for k in
                         ("study","code","runtime","dataset","reason","scores_sha256")]))
    if bundle["parent"]:
        parent = bundle["parent"]
        out.append(f'<p>Prior decision · {parent["mode"]} / {parent["decision"]["status"]} · <code>{parent["sha256"]}</code></p>')
    out.extend("<p>"+escape(msg)+"</p>" for msg in d["issues"])
    for t in d["tasks"]:
        out.append(f'<h2>{t["task"]}</h2><p>{t["wins"]} of {t["n"]} paired wins · {t["ties"]} ties</p>')
        prob = display(t["sign_p"]) if t["sign_p"] else "unavailable"
        out.append(f'<p>Largest paired change · {display(t["worst_delta"])} at {t["pairs"][0]["unit"]}'
                   f' · Two-sided sign test p = {prob} (ties excluded, descriptive only)</p>')
        out.append(table(["Statistic","Baseline","Candidate"], [
            [k,display(t["baseline"][k]),display(t["candidate"][k])]
            for k in ("mean","median","p90","max")]))
        out.append(table(["Rule","Observed","Required","Slack","Result"],
                         [[c["rule"],display(c["observed"]),c["op"]+" "+display(c["bound"]),
                           display(c["slack"]),c["status"]] for c in t["checks"]]))
        out.append("<p>Worst baseline units · "+", ".join(t["worst_baseline"])+"<br>Worst candidate units · "+", ".join(t["worst_candidate"])+"</p>")
        if t["above_ceiling"] is not None:
            out.append(f'<p>Above ceiling · {len(t["above_ceiling"])} &nbsp; {", ".join(t["above_ceiling"])}</p>')
        out.append("<details><summary>All pairs, largest deterioration first</summary>"+table(
            ["Unit",p["baseline"],p["candidate"],"Change"],
            [[r["unit"],display(r["baseline"]),display(r["candidate"]),display(r["delta"])] for r in t["pairs"]])+"</details>")
    out.append(f"""<footer>Negative slack means the rule failed. Display rounded to 12 significant digits.
Comparisons use exact fractions. Protocol timing and independence are unverified.
No models were rerun.<p>Protocol · <code>{bundle["lock"]["sha256"]}</code></p>
<p>Bundle · <code>{bundle["sha256"]}</code></p></footer></html>""")
    return "\n".join(out)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="seedverdict")
    cmds = parser.add_subparsers(dest="cmd", required=True)
    for name, args in {"lock":["policy"],"verify":["lock","scores"],"explore":["parent","lock"],
                       "confirm":["parent","lock","scores"],"replay":["bundle"]}.items():
        sub = cmds.add_parser(name)
        for arg in args:
            sub.add_argument(arg)
        if name in ("verify", "explore", "confirm"):
            sub.add_argument("--manifest")
            sub.add_argument("--expect-policy")
        if name in ("explore", "confirm"):
            sub.add_argument("--expect-parent")
        if name != "lock":
            sub.add_argument("--strict", action="store_true",
                             help="Require external pins and declared provenance")
        if name == "replay":
            sub.add_argument("--expect")
        else:
            sub.add_argument("-o","--out",required=True)
    a = parser.parse_args(argv)
    try:
        if a.cmd == "replay":
            require(not a.strict or a.expect, "Strict replay requires --expect")
            b = replay(parse(read(a.bundle)), a.expect)
            require(not a.strict or b["manifest"], "Strict replay requires a manifest")
            print("Replay matched", b["sha256"])
        else:
            if a.cmd == "lock":
                obj = lock(parse(read(a.policy)))
            else:
                parent = parse(read(a.parent)) if a.cmd != "verify" else None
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
                obj = assess(locked, scores, a.cmd, parent, manifest)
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
        print(b["mode"].upper(),d["status"],"| provenance", d["provenance"],
              "| eligible", d["eligible"])
        for error in d["issues"]:
            print(error)
        for task in d["tasks"]:
            for c in task["checks"]:
                if c["status"] == "FAILED":
                    print(task["task"],c["rule"],"missed by", display(-Fraction(c["slack"])))
        return 0 if d["eligible"] else 2 if b["mode"] == "explore" or d["status"]=="UNKNOWN" else 1
    except (ValueError, OSError, TypeError, csv.Error, RecursionError) as err:
        print("Error:",err,file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
