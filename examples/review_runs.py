"""Private reviewer tool for two independently pinned CI decisions."""
import argparse

from trialgate import ci
from trialgate.core import require


def review(first, second, check):
    """Recompute two runs. Each input is (plan_path, plan_pin, report_pin)."""
    rows = []
    for path, plan_pin, report_pin in (first, second):
        report = ci.audit(path, plan_pin)
        require(report["sha256"] == report_pin, "Review digest mismatch")
        require(check in report["checks"], "Selected check missing")
        row = report["checks"][check]
        require(row["gate"] in {"PASS", "FAIL"} and row["sha256"],
                "Selected check must have a definite decision")
        rows.append(row)
    require(rows[0]["kind"] == rows[1]["kind"], "Different check types")
    require(rows[0]["sha256"] != rows[1]["sha256"], "Repeated evidence digest")
    return tuple(row["gate"] for row in rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("check")
    for flag in ("--first", "--second"):
        parser.add_argument(flag, nargs=3, required=True, metavar=("PLAN", "PLAN_PIN", "REPORT_PIN"))
    args = parser.parse_args()
    try:
        gates = review(args.first, args.second, args.check)
    except (ValueError, OSError, RuntimeError, TypeError):
        print("Review incomplete. Check private evidence and original pins.")
        return 3
    print("Reproduced two decisions:", *gates)
    print("This checks replay only. Operator independence and adoption require external evidence.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
