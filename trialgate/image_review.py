"""Offline paired image diagnostics against a separately frozen inventory."""
import csv
import hashlib
import io
from fractions import Fraction

from .controls import _summary
from .core import digest, ident, require
from .images import cohort
from .outcomes import sha
from .uncertainty import paired_drop


def _validate(plan, pin):
    fields = {"schema", "cohort", "labels", "ordinal", "truth", "views", "minimum",
              "groups", "content", "draws", "seed", "training", "resolution"}
    require(type(plan) is dict and set(plan) == fields and plan["schema"] == "image-plan/v1"
            and digest(plan) == pin, "Invalid image plan or pin")
    split = plan["cohort"]
    require(type(split) is dict and set(split) == {"train", "validation", "test", "excluded", "schema"}
            and type(split["train"]) is list and type(split["excluded"]) is list, "Invalid split")
    require(cohort(split["train"] + split["excluded"], split["validation"], split["test"],
                   split["excluded"]) == split, "Expected canonical image cohort")
    labels, views = plan["labels"], plan["views"]
    for axis in (labels, views):
        require(type(axis) is list and 2 <= len(axis) <= 32 and all(map(ident, axis))
                and len(set(axis)) == len(axis), "Invalid labels or views")
    require(views[0] == "clean" and not {"image_id", "true_label", "majority"}.intersection(views),
            "Declare clean first, followed by comparator columns")
    require(type(plan["ordinal"]) is bool and type(plan["minimum"]) is int and plan["minimum"] > 0
            and type(plan["seed"]) is int and type(plan["draws"]) is int
            and 200 <= plan["draws"] <= 10000, "Invalid study settings")
    models = {"clean", "metadata"} if "metadata" in views else {"clean"}
    require(plan["training"] == dict.fromkeys(models, digest(split["train"])), "Unmatched training IDs")
    held = set(split["test"])
    require(type(plan["truth"]) is dict and plan["truth"].keys() == held
            and all(y in labels for y in plan["truth"].values()), "Missing or invalid truth")
    resolution = plan["resolution"]
    require(resolution is None or (type(resolution) is dict and resolution.keys() == held
            and all(map(ident, resolution.values()))), "Incomplete resolution map")
    # Only retained images enter overlap checks. Excluded copies may match a held-out file.
    overlaps = set()
    for field, valid in (("groups", ident), ("content", sha)):
        values = plan[field]
        if values is None:
            continue
        seen = {}
        require(type(values) is dict, "Expected per-image map")
        for part in ("train", "validation", "test"):
            for key in split[part]:
                value = values.get(key)
                require(valid(value), f"Missing or invalid {field}")
                if seen.setdefault(value, part) != part:
                    require(field == "content", "Overlapping groups across splits")
                    overlaps.add(value)
        require(len(values) == sum(len(split[k]) for k in ("train", "validation", "test")),
                "Unexpected image in map")
    return {part: sorted(k for k in split[part] if plan["content"][k] in overlaps)
            for part in ("train", "validation", "test")} if overlaps else {}


def review(raw, plan, *, expect_plan, diagnose_overlap=False):
    """Validate a wide prediction CSV. Groups, hashes and truth belong to the plan."""
    overlap = _validate(plan, expect_plan)
    require(not overlap or diagnose_overlap is True, "Duplicate content across splits")
    require(type(raw) is bytes and len(raw) <= 16_000_000, "Expected CSV up to 16 MB")
    reader = csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    views, labels, truth = plan["views"], plan["labels"], plan["truth"]
    require(next(reader, None) == ["image_id", "true_label", *views], "Unexpected image header")
    predictions = {}
    for line, row in enumerate(reader, 2):
        require(len(row) == 2 + len(views) and row[0] not in predictions
                and truth.get(row[0]) == row[1] and all(v in labels for v in row[2:]),
                f"Invalid image prediction or target at record {line}")
        predictions[row[0]] = dict(zip(views, row[2:]))
    require(predictions.keys() == truth.keys(), "Incomplete image predictions")
    groups = {k: plan["groups"][k] if plan["groups"] else k for k in truth}
    rows = {k: dict(target=y, group=groups[k]) for k, y in truth.items()}
    minimum = plan["minimum"]

    def summarize(subset):
        scores = {}
        for arm in views:
            result = _summary(subset, predictions, labels, arm, minimum)
            if not plan["ordinal"]:
                del result["qwk"]
            scores[arm] = result
        return scores

    slices = {}
    for key, name in (plan["resolution"] or {}).items():
        slices.setdefault(name, {})[key] = rows[key]
    require(len(slices) <= 256 and len(slices)*len(labels)**2*len(views) <= 500_000,
            "Too many resolution cells. Declare coarser strata in a new study.")
    clean = {k: predictions[k]["clean"] == y for k, y in truth.items()}
    require(len(set(groups.values())) * plan["draws"] * (len(views)-1) <= 50_000_000,
            "Excessive resampling workload. Reduce draws or comparison arms.")
    shifts = {}
    for arm in views[1:]:
        after = {k: predictions[k][arm] == y for k, y in truth.items()}
        summary = paired_drop(clean, after, groups, minimum=max(minimum, 2),
                              seed=plan["seed"], draws=plan["draws"])
        summary.update(lost=sum(clean[k] and not after[k] for k in truth),
                       gained=sum(after[k] and not clean[k] for k in truth),
                       flips=sum(predictions[k][arm] != predictions[k]["clean"] for k in truth),
                       by_class={})
        for label in labels:
            keys = [k for k in truth if truth[k] == label]
            support = len({groups[k] for k in keys})
            summary["by_class"][label] = dict(
                groups=support, support=len(keys),
                recall_drop=str(Fraction(sum(int(clean[k])-int(after[k]) for k in keys),
                                         len(keys))) if support >= minimum else None)
        shifts[arm] = summary
    content = plan["content"]
    report = dict(schema="paired-images/v1", eligible=False, status="UNKNOWN",
                  plan_sha256=expect_plan, source_sha256=hashlib.sha256(raw).hexdigest(),
                  images=len(truth), labels=labels, patient_independence="unverified",
                  resampling_unit="declared_group" if plan["groups"] else "image",
                  duplicate_hashes=None if content is None else len(content)-len(set(content.values())),
                  overall=summarize(rows), paired=shifts,
                  by_resolution={k: summarize(v) for k, v in slices.items()})
    report["split_check"] = ("OVERLAP" if overlap else
                             "NO_EXACT_MATCH" if content else "UNVERIFIED")
    report["overlap"] = overlap
    report["sha256"] = digest(report)
    return report


def similar_pairs(split, fingerprints, *, max_distance, limit=100):
    """Screen externally computed 64-bit perceptual hashes. Never change membership."""
    require(type(fingerprints) is dict and type(max_distance) is int and 0 <= max_distance <= 64
            and type(limit) is int and 1 <= limit <= 1000, "Invalid screening settings")
    names = ("train", "validation", "test")
    require(type(split) is dict and all(type(split.get(name)) is list for name in names),
            "Missing split")
    keys = [key for name in names for key in split[name]]
    require(all(ident(k) for k in keys) and len(keys) == len(set(keys))
            and set(keys) == fingerprints.keys() and all(
                type(v) is str and len(v) == 16 and all(c in "0123456789abcdef" for c in v)
                for v in fingerprints.values()), "Expected one 64-bit hex fingerprint per image")
    require(sum(len(split[x])*len(split[y]) for i, x in enumerate(names)
                for y in names[i+1:]) <= 10_000_000, "Screen smaller cohorts or use an indexed search")
    values = {k: int(v, 16) for k, v in fingerprints.items()}
    matches, count = [], 0
    for i, name in enumerate(names):
        for other in names[i+1:]:
            right = sorted(split[other])
            for a in sorted(split[name]):
                for b in right:
                    distance = (values[a] ^ values[b]).bit_count()
                    if distance <= max_distance:
                        count += 1
                        if len(matches) < limit:
                            matches.append(dict(left=a, right=b, distance=distance))
    return dict(eligible=False, candidates=count, examples=matches, truncated=count > limit,
                max_distance=max_distance, cohort_sha256=digest(split),
                fingerprints_sha256=digest(fingerprints))
