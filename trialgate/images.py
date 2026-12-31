"""Private reconciliation of image-level exports. No pixels or patient IDs required."""
import csv
import hashlib
import io

from .controls import _summary
from .core import digest, ident, require

HEADER = ["image_id", "true_label", "full_prediction", "metadata_prediction", "resolution"]


def _ids(values):
    require(type(values) is list and all(ident(k) for k in values)
            and len(values) == len(set(values)), "Expected unique opaque image IDs")
    return set(values)


def cohort(train, validation, test, excluded):
    """Record a declared exclusion list. Duplicate discovery is an upstream task."""
    original, val, held, removed = map(_ids, (train, validation, test, excluded))
    retained = original-removed
    require(retained and held and removed <= original and not val & held
            and not retained & (val | held), "Missing or overlapping cohort")
    return dict(schema="image-cohort/v1", train=sorted(retained), validation=sorted(val),
                test=sorted(held), excluded=sorted(removed))


def reconcile(raw, inventory, *, expect_inventory, full_train_sha256, metadata_train_sha256,
              labels, minimum):
    """Require matched model training-ID attestations and the entire held-out population."""
    require(type(inventory) is dict and inventory.get("schema") == "image-cohort/v1"
            and set(inventory) == {"schema", "train", "validation", "test", "excluded"}
            and digest(inventory) == expect_inventory, "Wrong cohort")
    train, val, held, excluded = [_ids(inventory[k]) for k in ("train", "validation", "test", "excluded")]
    require(train and held and not train & (val | held | excluded) and not val & held,
            "Invalid cohort")
    require(full_train_sha256 == metadata_train_sha256 == digest(sorted(train)), "Unmatched training pools")
    require(type(labels) is list and 2 <= len(labels) <= 32 and all(ident(k) for k in labels)
            and len(set(labels)) == len(labels) and type(minimum) is int and minimum > 0,
            "Declare ordered class strings and a support threshold")
    require(type(raw) is bytes and len(raw) <= 16_000_000, "Expected a UTF-8 CSV up to 16 MB")
    reader = csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    require(next(reader, None) == HEADER, "Expected " + ",".join(HEADER))
    rows, outputs, slices = {}, {}, {}
    for row in reader:
        require(len(row) == len(HEADER), "Invalid image record")
        key, target, full, metadata, resolution = row
        require(key in held and key not in rows and ident(resolution)
                and all(v in labels for v in (target, full, metadata)), "Unmatched or invalid prediction")
        rows[key] = dict(target=target, group=key)
        outputs[key] = dict(full=full, metadata=metadata)
        slices.setdefault(resolution, {})[key] = rows[key]
    require(rows.keys() == held, "Missing held-out images")

    def summarize(subset):
        return {arm: _summary(subset, outputs, labels, arm, minimum) for arm in ("full", "metadata")}

    report = dict(schema="image-review/v1", eligible=False, evidence="matched_export",
                  patient_independence="unknown", unit="image", labels=labels, minimum=minimum,
                  train_sha256=full_train_sha256, cohort_sha256=expect_inventory,
                  source_sha256=hashlib.sha256(raw).hexdigest(), excluded=len(excluded),
                  images=len(held), overall=summarize(rows),
                  by_resolution={k: summarize(v) for k, v in slices.items()})
    report["sha256"] = digest(report)
    return report
