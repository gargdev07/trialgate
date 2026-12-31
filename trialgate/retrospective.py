"""Descriptive reconciliation of historical CSV exports without an independent inventory."""
from __future__ import annotations

import csv
import hashlib
import io
from functools import lru_cache
from heapq import heappush, heappushpop
from collections import Counter, defaultdict
from statistics import median

from . import sdk
from .core import digest, ident, require
from .forecast import amount, display, timestamp

_REQUIRED = {"entity", "period", "actual", "candidate"}
_OPTIONAL = {"predicted_at", "deadline", "available_at", "missing", "imputation", "model_version"}


@sdk._validated
def player_gameweek(raw: bytes, *, rolling_five=False) -> sdk.Result:
    """Map a historical player export without inferring dates or replacing missing data."""
    require(isinstance(raw, bytes) and len(raw) <= sdk.MAX_BYTES, "Expected CSV up to 16 MB")
    rows = csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    header = next(rows, [])
    ids = set(header) & {"player_id", "player"}
    fields = {"gameweek", "prediction", "actual", "baseline"}
    extra = {"minutes", "played"}
    require(len(header) == len(set(header)) and len(ids) == 1
            and fields <= set(header) <= ids | fields | _OPTIONAL | extra,
            "Expected one player identifier, gameweek, prediction, actual and baseline")
    mapping = {ids.pop(): "entity", "gameweek": "period", "prediction": "candidate",
               "baseline": "baseline_naive"}
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    columns = [mapping.get(k, k) for k in header]
    selected = [i for i, k in enumerate(columns) if k not in extra]
    writer.writerow([columns[i] for i in selected])
    extra_fields = bool(rolling_five or extra.intersection(header))
    for line, values in enumerate(rows, 2):
        require(len(values) == len(header), f"Malformed record {line}")
        writer.writerow([values[i] for i in selected])
    # Re-read optional columns after the core audit releases its working set.
    del rows
    report = audit(output.getvalue()).report
    output.close()
    del report["sha256"]
    if extra_fields:
        from .gameweek import diagnostics
        reader = csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
        next(reader)
        records = ((line, dict(zip(columns, values))) for line, values in enumerate(reader, 2))
        report["diagnostics"] = diagnostics(records, rolling_five)
    report.update(source_sha256=hashlib.sha256(raw).hexdigest(), column_mapping=mapping)
    report["sha256"] = digest(report)
    return sdk._result("retrospective", report)


def _summary(errors, arms):
    count = len(errors)
    if not count:
        return {"count": 0}
    means = {arm: sum(row[arm] for row in errors) / count for arm in arms}
    return dict(count=count, mae={k: display(v) for k, v in means.items()},
                relative_reduction={k: display(1 - means["candidate"] / v) if v else None
                                    for k, v in means.items() if k != "candidate"})


@sdk._validated
def audit(text: str) -> sdk.Result:
    """Compare complete cases only. This unpinned report can never pass a gate."""
    text = sdk._text(text)
    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    header = next(reader, [])
    require(len(header) == len(set(header)) and _REQUIRED <= set(header), "Invalid CSV header")
    baselines = sorted(set(header) - _REQUIRED - _OPTIONAL)
    require(baselines and all(k.startswith("baseline_") and ident(k[9:]) for k in baselines),
            "Declare at least one baseline_NAME and no unknown fields")
    arms = ["candidate", *baselines]
    periods, entities = defaultdict(list), defaultdict(list)
    seen, missing, zeros, declarations = set(), Counter(), Counter(), Counter()
    problems, complete, ranked = [], [], []
    parse_amount = lru_cache(maxsize=1024)(amount)
    for line, values in enumerate(reader, 2):
        require(len(values) == len(header), f"Malformed record {line}")
        row = dict(zip(header, values))
        key = entity, period = row["entity"], row["period"]
        require(ident(entity) and ident(period), f"Invalid identifier at record {line}")
        require(key not in seen, f"Duplicate entity and period at record {line}")
        seen.add(key)
        periods[period]
        entities[entity]
        times = {k: timestamp(row[k]) for k in ("predicted_at", "deadline", "available_at")
                 if row.get(k)}
        declarations.update(k for k in _OPTIONAL if row.get(k))
        reasons = []
        issued = times.get("predicted_at")
        if issued and times.get("deadline", issued) < issued:
            reasons.append("late_prediction")
        if issued and times.get("available_at", issued) > issued:
            reasons.append("future_feature")
        flag = row.get("missing", "")
        require(flag in ("", "0", "1"), f"Invalid missing flag at record {line}")
        if flag == "1" and not row.get("imputation", "").strip():
            reasons.append("missing_without_imputation_record")
        if row.get("imputation") and flag != "1":
            reasons.append("unreconciled_imputation")
        fields = ["actual", *arms]
        numbers = {k: parse_amount(row[k]) for k in fields if row[k] != ""}
        absent = [k for k in fields if k not in numbers]
        missing.update(absent)
        zeros.update(k for k, v in numbers.items() if v == 0)
        if reasons or absent:
            problems.append(dict(record=line, reasons=reasons, absent=absent))
        if absent:
            continue
        errors = {arm: abs(numbers[arm] - numbers["actual"]) for arm in arms}
        complete.append(errors)
        periods[period].append(errors)
        entities[entity].append(errors)
        keep = heappush if len(ranked) < 10 else heappushpop
        keep(ranked, (errors["candidate"], line))
    require(seen, "No data records")
    summary = _summary(complete, arms)
    if complete:
        summary["rmse"] = {k: display(sum(row[k] ** 2 for row in complete) / len(complete), True)
                           for k in arms}
    sensitivity = {}
    if len(complete) > 1:
        for arm in baselines:
            advantage = sum(e[arm] - e["candidate"] for e in complete)
            effects = [(advantage - sum(r[arm] - r["candidate"] for r in rows)) /
                       (len(complete) - len(rows)) for rows in periods.values()
                       if 0 < len(rows) < len(complete)]
            if effects:
                sensitivity[arm] = [display(min(effects)), display(max(effects))]
    by_entity = {}
    for key, rows in entities.items():
        entry = by_entity[key] = _summary(rows, arms)
        if rows:
            entry["median_candidate_error"] = display(median([e["candidate"] for e in rows]))
    report = dict(schema="retrospective/v1", status="UNKNOWN", eligible=False,
                  evidence="historical_export_only", inventory="unverified", timing="unverified",
                  input_sha256=hashlib.sha256(text.encode()).hexdigest(), submitted=len(seen),
                  complete_cases=summary, missing=dict(missing), zeros=dict(zeros),
                  declared_fields=dict(declarations), review=problems,
                  period={k: _summary(rows, arms) for k, rows in periods.items()},
                  entity=by_entity, leave_period_out_advantage=sensitivity,
                  largest_errors=[dict(record=i, absolute=display(v)) for v, i in sorted(ranked, reverse=True)[:10]])
    report["sha256"] = digest(report)
    return sdk._result("retrospective", report)
