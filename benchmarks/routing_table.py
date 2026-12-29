"""Proposed routing table only. Never consume this synthetic model as a gate."""
from itertools import product


def route(risk, readback, selected):
    if risk not in ("high", "routine") or type(selected) is not bool:
        raise ValueError("Invalid risk or selection")
    if risk == "high":
        return "PANEL_RISK"
    if readback not in ("CONFIRMED", "REFUTED", "UNKNOWN"):
        raise ValueError("Invalid readback")
    if readback == "UNKNOWN":
        return "PANEL_UNRESOLVED"
    return "PANEL_AUDIT" if selected else "EVIDENCE_REVIEW"


def check():
    rows = {}
    for risk, readback, selection in product(
            ("high", "routine"), ("CONFIRMED", "REFUTED", "UNKNOWN"), (True, False)):
        tier = route(risk, readback, selection)
        direct = risk == "routine" and readback != "UNKNOWN" and not selection
        if direct != (tier == "EVIDENCE_REVIEW"):
            raise ValueError("Unexpected review bypass")
        rows[risk, readback, selection] = tier
    return rows


if __name__ == "__main__":
    for case, path in check().items():
        print(*case, path)
