"""Exploratory controls for the public steel study, separate from reproduction."""
from fractions import Fraction

import cv2
import numpy as np
from sklearn.ensemble import RandomForestClassifier

from trialgate.controls import study
from trialgate.core import digest, require
from trialgate.image_review import similar_pairs
from trialgate.images import cohort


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
    print("Exploratory controls", result["sha256"], "eligible", result["eligible"])
