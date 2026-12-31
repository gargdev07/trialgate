"""Create synthetic paired predictions and a separately pinnable study plan."""
import json
import sys
from pathlib import Path

from trialgate.core import digest
from trialgate.images import cohort


def write(folder):
    folder.mkdir(parents=True, exist_ok=False)
    split = cohort(["train1", "train2"], [], ["x", "y", "z", "w"], [])
    plan = dict(schema="image-plan/v1", cohort=split, labels=["A", "B"], ordinal=False,
                truth={"x": "A", "y": "B", "z": "A", "w": "B"},
                views=["clean", "contrast"], minimum=2, groups=None, content=None,
                draws=1000, seed=42, training={"clean": digest(split["train"])}, resolution=None)
    (folder/"plan.json").write_text(json.dumps(plan), encoding="utf8")
    (folder/"predictions.csv").write_text(
        "image_id,true_label,clean,contrast\nx,A,A,A\ny,B,B,A\nz,A,A,B\nw,B,A,B\n", encoding="utf8")
    return digest(plan)


if __name__ == "__main__":
    print(write(Path(sys.argv[1])))
