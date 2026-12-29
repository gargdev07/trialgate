"""Reconcile an unmodified historical player forecast CSV. Always advisory."""
import argparse
import csv
import hashlib
import io
import json
from collections import Counter, defaultdict
from fractions import Fraction
from pathlib import Path

from trialgate import retrospective, sdk
from trialgate.core import digest
from trialgate.forecast import amount, display


def reconcile(raw, entity="player_id", reported=None):
    if entity not in ("player_id", "player"):
        raise ValueError("Choose player_id or player")
    if len(raw) > 16_000_000:
        raise ValueError("Export exceeds 16 MB")
    mapping = {entity: "entity", "gameweek": "period", "prediction": "candidate",
               "actual": "actual", "baseline": "baseline_naive"}
    source = csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    header = next(source, [])
    if len(header) != len(mapping) or set(header) != set(mapping):
        raise ValueError(f"Expected exactly {list(mapping)} in any order. Check --entity.")
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, lineterminator="\r\n")
    writer.writerow([mapping[k] for k in header])
    weeks = defaultdict(Counter)
    seen = {}
    for i, row in enumerate(source, 2):
        if len(header) != len(row):
            raise ValueError(f"Wrong field count at record {i}")
        fields = dict(zip(header, row))
        week = fields["gameweek"]
        key = (fields[entity], week)
        if key in seen:
            raise ValueError(f"Duplicate player-week at records {seen[key]} and {i}")
        seen[key] = i
        writer.writerow(row)
        weeks[week]["submitted"] += 1
        for k in ("prediction", "baseline", "actual"):
            if not fields[k]:
                weeks[week]["missing_"+k] += 1
    audit = retrospective.audit(stream.getvalue()).report
    complete = audit["complete_cases"]
    coverage = display(Fraction(complete["count"], len(seen)))
    rates = {}
    for week, counts in weeks.items():
        counts["complete"] = audit["period"][week]["count"]
        rates[week] = Fraction(counts["submitted"]-counts["complete"], counts["submitted"])
    errors = {k: Fraction(v["mae"]["candidate"]) for k, v in audit["period"].items() if v["count"]}
    best, worst = min(errors.values(), default=None), max(errors.values(), default=None)
    differences = {}
    if reported is not None:
        if not complete["count"]:
            raise ValueError("No complete cases to compare")
        for arm, value in zip(("candidate", "baseline_naive"), reported, strict=True):
            if amount(value) < 0:
                raise ValueError("Reported MAE cannot be negative")
            differences[arm] = display(Fraction(complete["mae"][arm])-amount(value))
    result = dict(schema="export-review/v1", status="UNKNOWN", eligible=False,
                  source_sha256=hashlib.sha256(raw).hexdigest(), mapping=mapping,
                  coverage=coverage, weeks=dict(weeks), historical=audit,
                  best=sorted(k for k in errors if errors[k] == best),
                  worst=sorted(k for k in errors if errors[k] == worst),
                  missing_rates={k: display(v) for k, v in rates.items()},
                  above_average_missing=sorted(k for k, v in rates.items()
                                               if v > 1-Fraction(complete["count"], len(seen))),
                  reported=reported, reconstructed_minus_reported=differences)
    result["sha256"] = digest(result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--entity", choices=["player_id", "player"], default="player_id")
    parser.add_argument("--reported", nargs=2, metavar=("CANDIDATE_MAE", "BASELINE_MAE"))
    parser.add_argument("-o", required=True, type=Path)
    args = parser.parse_args()
    try:
        with args.source.open("rb") as stream:
            report = reconcile(stream.read(16_000_001), args.entity, args.reported)
        with args.o.open("x", encoding="utf8") as out:
            json.dump(report, out, indent=2)
    except (OSError, ValueError, csv.Error, sdk.InputError) as exc:
        parser.exit(3, str(exc)+"\n")
    print("UNKNOWN", report["historical"]["complete_cases"], report["source_sha256"])
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
