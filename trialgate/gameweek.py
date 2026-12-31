"""Exploratory participation and explicitly selected rolling-five diagnostics."""
from collections import Counter, defaultdict
from fractions import Fraction
from functools import lru_cache

from .core import require
from .forecast import amount, display


def participation(row, line):
    minutes, played = row.get("minutes", ""), row.get("played", "")
    require(not minutes or (minutes.isascii() and minutes.isdigit() and len(minutes) <= 6),
            f"Invalid minutes at record {line}")
    require(played in ("", "0", "1"), f"Invalid played flag at record {line}")
    if minutes:
        inferred = str(int(int(minutes) > 0))
        require(not played or played == inferred, f"Conflicting participation at record {line}")
        played = inferred
    return {"1": "played", "0": "did_not_play", "": "unknown"}[played]


def diagnostics(records, rolling):
    groups = defaultdict(lambda: [0, 0, 0])
    parse_amount = lru_cache(maxsize=1024)(amount)
    history = defaultdict(list)
    for line, row in records:
        name = participation(row, line)
        errors = groups[name]
        actual, candidate, baseline = (parse_amount(row[k]) if row[k] else None
                                       for k in ("actual", "candidate", "baseline_naive"))
        if None not in (actual, candidate, baseline):
            errors[0] += 1
            errors[1] += abs(candidate - actual)
            errors[2] += abs(baseline - actual)
        if rolling:
            week = row["period"]
            require(week.isascii() and week.isdigit() and len(week) <= 9 and str(int(week)) == week
                    and int(week) > 0, "Rolling baseline requires positive canonical gameweeks")
            history[row["entity"]].append((int(week), line, actual, baseline))

    result = {"exploratory": True, "participation": {}}
    for name, errors in sorted(groups.items()):
        n, candidate_sum, baseline_sum = errors
        entry = result["participation"][name] = {"complete": n}
        if n:
            model, naive = candidate_sum / n, baseline_sum / n
            entry.update(candidate_mae=display(model), baseline_mae=display(naive),
                         advantage=display(naive - model))
    if rolling:
        result["rolling_five"] = reconstruct(history)
    return result


def reconstruct(history):
    """Use preceding exported observations only. Unknown history stays unknown."""
    reasons = Counter()
    mismatches, unresolved = [], []
    for player in history.values():
        previous = []
        for week, line, actual, baseline in sorted(player):
            if baseline is None or None in previous:
                unresolved.append(line)
                if baseline == 0:
                    reasons["unresolved"] += 1
            else:
                mean = sum(previous) / len(previous) if previous else Fraction(0)
                expected = round(max(Fraction(0), mean), 4)
                if baseline != expected:
                    mismatches.append(line)
                if baseline == 0:
                    if expected:
                        label = "unexplained"
                    elif not previous:
                        label = "week_one" if week == 1 else "first_observation"
                    elif mean < 0:
                        label = "clipped_negative"
                    else:
                        label = "zero_mean" if mean == 0 else "rounded"
                    reasons[label] += 1
            previous = previous[-4:] + [actual]
    return dict(zero_reasons=dict(reasons), mismatched_records=sorted(mismatches),
                unresolved_records=sorted(unresolved), upstream_missingness="unverified")
