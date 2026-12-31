"""Reconcile independently pinned creation, dispatch and gate-side records."""
from .core import digest, ident, require
from .forecast import timestamp
from .outcomes import valid_time


def inventory(source, routes, as_of):
    cutoff = timestamp(as_of)
    for doc, schema in ((source, "work-source/v2"), (routes, "work-routes/v2")):
        require(set(doc) == {"schema", "as_of", "items"} and doc["schema"] == schema
                and doc["as_of"] == as_of and type(doc["items"]) is dict
                and all(ident(k) for k in doc["items"]), "Invalid ledger snapshot")
    for entry in source["items"].values():
        require(type(entry) is dict and set(entry) == {"created_at", "verdict"}
                and timestamp(entry["created_at"]) <= cutoff, "Invalid creation record")
        verdict = entry["verdict"]
        if verdict is not None:
            require(type(verdict) is dict and set(verdict) == {"recorded_at", "checks_sha256"}
                    and timestamp(verdict["recorded_at"]) <= cutoff
                    and isinstance(verdict["checks_sha256"], str), "Invalid verdict record")
    for when in routes["items"].values():
        require(timestamp(when) <= cutoff, "Route outside snapshot")
    return set(source["items"]), set(routes["items"])


def reconcile(source, routes, rows, checks):
    """Return disqualifying evidence gaps. Never infer persistence from a report."""
    gaps = {key: set() for key in ("missing_record", "late", "record_mismatch",
                                    "invalid_sequence", "creation_mismatch")}
    for key, entry in source["items"].items():
        row = rows.get(key)
        verdict = entry["verdict"]
        created = timestamp(entry["created_at"])
        route = routes["items"].get(key)
        if route and timestamp(route) < created:
            gaps["invalid_sequence"].add(key)
        if verdict is None:
            gaps["missing_record"].add(key)
        elif key not in checks or digest(checks[key]) != verdict["checks_sha256"]:
            gaps["record_mismatch"].add(key)
        if not row:
            continue
        if created != timestamp(row["contract"]["opened"]):
            gaps["creation_mismatch"].add(key)
        due = timestamp(row["contract"]["due"])
        verified = [valid_time(r["check"].get("verified")) for r in row["reviews"].values()
                    if r["check"]]
        if any(t and t > due for t in verified):
            gaps["late"].add(key)
        if verdict is None:
            continue
        recorded = timestamp(verdict["recorded_at"])
        if recorded > due:
            gaps["late"].add(key)
        if (recorded < created or not verified or
                any(not t or t > recorded or (route and t < timestamp(route)) for t in verified)):
            gaps["invalid_sequence"].add(key)
    return gaps
