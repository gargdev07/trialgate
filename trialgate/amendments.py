"""Conservative handling of one invalid paired trial in a recorded history."""
import csv
import io
import re


def validate_replacement(change, parent, protocol, records, old_records, old_issues, manifest):
    """Return validation errors by raising ValueError before making a decision."""
    from .core import ident, require

    fields = {"task", "exclude", "replace", "reason", "reviewer", "evidence_sha256"}
    require(type(change) is dict and set(change) == fields, "Invalid replacement fields")
    require(parent["mode"] in ("verify", "confirm"), "Amend an original trial only")
    task, old, new = (change[k] for k in ("task", "exclude", "replace"))
    require(all(ident(v) for v in (task, old, new, change["reviewer"])), "Invalid replacement ID")
    require(isinstance(change["reason"], str) and 0 < len(change["reason"].strip()) <= 500,
            "Document the exclusion")
    proof = change["evidence_sha256"]
    require(isinstance(proof, str) and re.fullmatch("[0-9a-f]{64}", proof),
            "A reference to independent input evidence is required")
    require(new not in parent["decision"]["exposed_units"], "Replacement already used")
    before = parent["lock"]["protocol"]
    require(task in before["tasks"] and old in before["tasks"][task]["units"],
            "Unknown excluded unit")
    expected = sorted(f"Invalid score: {(task, old, arm)!r}"
                      for arm in (before["baseline"], before["candidate"]))
    require(old_issues == expected == parent["decision"]["issues"],
            "Only one paired invalid observation can be proposed for replacement")
    rows = csv.reader(io.StringIO(parent["scores"], newline=""), strict=True)
    next(rows)
    invalid = [r[3].lower() for r in rows if r[:2] == [task, old]]
    require(all(v in {"nan", "inf", "-inf", "+inf"} for v in invalid),
            "Both scores must be explicitly non-finite")
    for name, spec in before["tasks"].items():
        after = protocol["tasks"][name]
        require(after["rules"] == spec["rules"], "Cannot change thresholds during replacement")
        units = set(spec["units"])
        if name == task:
            units.remove(old)
            units.add(new)
        require(set(after["units"]) == units, "Unexpected cohort edit")
    require(all(records.get(k) == v for k, v in old_records.items()), "Existing scores changed")
    if manifest:
        previous = parent["manifest"]
        require(all(manifest[k] == previous[k] for k in ("code", "runtime", "dataset")),
                "Replacement changed study environment")
        for name, mapping in previous["units"].items():
            for unit, fingerprint in mapping.items():
                if (name, unit) != (task, old):
                    require(manifest["units"][name][unit] == fingerprint, "Retained fingerprint changed")
                require(manifest["units"][task][new] != fingerprint, "Replacement content reused")
