"""Exploratory controls for the public steel study, separate from reproduction."""
from fractions import Fraction

import csv
import io

import cv2
import numpy as np
from sklearn.ensemble import RandomForestClassifier

from trialgate.controls import study
from trialgate.core import digest, require
from trialgate.image_review import similar_pairs
from trialgate.images import cohort
from trialgate.subgroups import audit


def fingerprint(gray):
    """64-bit horizontal difference hash after area downsampling."""
    small = cv2.resize(gray, (9, 8), interpolation=cv2.INTER_AREA)
    return np.packbits(small[:, 1:] > small[:, :-1]).tobytes().hex()


def run(images, sizes, hashes, labels, train, held, removed, extract):
    excluded = set(removed)
    retained = [int(i) for i in train if i not in excluded]
    require(not {hashes[i] for i in retained} & {hashes[i] for i in held}, "Exact overlap")
    # Preserve the originally shuffled training order when the study sorts IDs.
    keys = {i: f"row{j:04d}" for j, i in enumerate([*train, *held])}
    split = cohort([keys[i] for i in train], [], [keys[i] for i in held], [keys[i] for i in removed])
    active = [*retained, *held]
    screen = similar_pairs(split, {keys[i]: fingerprint(images[i]) for i in active},
                           max_distance=4, limit=10)
    print("Difference hash candidates", screen["candidates"], screen["examples"], flush=True)
    # An independent pixel check ranks candidates. A small difference hash
    # alone is especially weak evidence on low-texture images.
    codes = [int(fingerprint(image), 16) for image in images]
    distances = []
    for i in retained:
        for j in held:
            if (codes[i] ^ codes[j]).bit_count() <= 4:
                require(images[i].shape == images[j].shape, "Unmatched image dimensions")
                distances.append(float(cv2.norm(images[i], images[j], cv2.NORM_L1)/images[i].size))
    require(len(distances) == screen["candidates"], "Screen disagreement")
    print("Pixel equality", distances.count(0.), "lowest mean absolute differences", sorted(distances)[:5])
    matrix = np.stack([extract(image) for image in images])
    properties = [[*image.shape, size] for image, size in zip(images, sizes)]

    def samples(indices):
        return {keys[i]: dict(group=hashes[i], target=str(labels[i]), stratum="all",
                              metadata=keys[i], views={"clean": int(i)}) for i in indices}

    def fit(x, y, views, seed):
        model = RandomForestClassifier(n_estimators=250, random_state=seed, n_jobs=2,
                                       class_weight="balanced_subsample")
        model.fit(matrix[list(x.values())], [y[k] for k in x])
        predicted = model.predict(matrix[[row["clean"] for row in views.values()]])
        return {k: {"clean": str(v)} for k, v in zip(views, predicted)}

    lookup = {keys[i]: properties[i] for i in active}

    def metadata(x, y, views, seed):
        model = RandomForestClassifier(n_estimators=50, random_state=seed, n_jobs=1,
                                       class_weight="balanced_subsample")
        model.fit([lookup[k] for k in x], [y[k] for k in x])
        return dict(zip(views, map(str, model.predict([lookup[k] for k in views]))))

    result = study(samples(retained), samples(held), labels=sorted(set(labels.tolist())),
                   fit_predict=fit, metadata_fit=metadata, minimum=5, seed=42,
                   config_sha256=digest(["steel-features-v1", 250, "balanced_subsample"]),
                   metadata_config_sha256=digest(["dimensions-and-bytes", 50, "balanced_subsample", lookup]),
                   draws=5, metadata_draws=99)
    for arm in ("clean", "metadata", "majority"):
        print("Control", arm, "accuracy", float(Fraction(result["overall"][arm]["accuracy"])))
    for arm, budget in result["budgets"].items():
        print("Shuffle", arm, {k: budget[k] for k in
              ("draws", "unique_permutations", "observed_hits", "exceedances", "upper_tail", "minimum_p")})
    for name, cols in (("dimensions", [0, 1]), ("bytes", [2])):
        data = np.asarray(properties)[:, cols]
        independent = RandomForestClassifier(n_estimators=50, random_state=42, n_jobs=1,
                                             class_weight="balanced_subsample")
        independent.fit(data[retained], labels[retained])
        output = independent.predict(data[held])
        print("Ablation", name, "correct", int((output == labels[held]).sum()))
    print("Distinct dimensions", len(set(tuple(img.shape) for img in images)))
    score_classes(result["predictions"], labels, held, keys)
    print("Exploratory controls", result["sha256"], "eligible", result["eligible"])


def score_classes(predictions, labels, held, keys):
    text = io.StringIO()
    writer = csv.writer(text)
    writer.writerow(["id", "target", "full", "metadata"])
    for i in held:
        row = predictions[keys[i]]
        writer.writerow([keys[i], labels[i], row["clean"], row["metadata"]])
    plan = dict(schema="subgroups/v1", key=["id"], target="target", candidate="full",
                baseline="metadata", metric="accuracy", sampling={"kind": "paired"},
                partitions=[dict(columns=["target"], purpose="exploratory")],
                minimum_units=20, minimum_rows=20, draws=1000, seed=42, test="none")
    report = audit(text.getvalue().encode(), plan, expect_plan=digest(plan)).report
    for cell in report["groups"]:
        print("Class", cell["group"]["target"], cell["complete"], "full", cell["candidate"],
              "metadata", cell["baseline"], "advantage", cell["advantage"])
    require(report["overall"]["complete"] == len(held), "Incomplete class audit")
