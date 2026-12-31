"""Optional NEU-CLS reproduction. Supply the original Figshare archive, never weights."""
import csv
import hashlib
import io
import json
import sys
from fractions import Fraction
from pathlib import Path
from zipfile import ZipFile

import cv2
import numpy as np
import sklearn
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, f1_score
from sklearn.model_selection import train_test_split

from trialgate.core import digest, require
from trialgate.image_review import review
from trialgate.images import cohort

ARCHIVE = "df3f85c2826ac2f3b9fa1a9bc750781a80775c9fba00f7b8bc86138bfb4b1e94"
HOLDOUT = "26f63a336a40856b4af09a6ec8bf0daa27e6801ab79cb0cd8a29d253ab9480f5"
# Published correct counts, macro F1 (six decimals) and changed predictions.
REFERENCE = {"clean": (338, .939231, 0), "noise": (320, .888087, 31),
             "blur": (336, .933577, 10), "brightness": (300, .839553, 45),
             "contrast": (279, .773130, 72), "jpeg": (336, .933486, 8)}
HOG = cv2.HOGDescriptor((64, 64), (16, 16), (8, 8), (8, 8), 9)
FILTERS = [cv2.getGaborKernel((15, 15), 4., np.deg2rad(a), scale, .5, 0, ktype=cv2.CV_32F)
           for a in range(0, 180, 45) for scale in (4., 8.)]


def features(image):
    small = cv2.resize(image, (64, 64), interpolation=cv2.INTER_AREA)
    gray = small.astype(np.float32)
    responses = [cv2.filter2D(gray, -1, kernel) for kernel in FILTERS]
    cells = [gray[y:y+16, x:x+16] for y in range(0, 64, 16) for x in range(0, 64, 16)]
    stats = [v for data in responses + cells for v in (data.mean(), data.std())]
    return np.concatenate((HOG.compute(small).ravel(), np.asarray(stats, dtype=np.float32)))


def transform(image, arm, index):
    if arm == "clean":
        return image
    if arm == "jpeg":
        ok, encoded = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 45])
        require(ok, "JPEG encoding failed")
        return cv2.imdecode(encoded, cv2.IMREAD_GRAYSCALE)
    if arm == "blur":
        return cv2.GaussianBlur(image, (5, 5), 0)
    x = image.astype(np.float32)
    if arm == "noise":
        x = x + np.random.default_rng(42+index).normal(0, 12, x.shape)
    elif arm == "brightness":
        x += 25
    elif arm == "contrast":
        x = (x-127.5)*.65+127.5
    else:
        raise ValueError(arm)
    return np.clip(x, 0, 255).astype(np.uint8)


def run(path):
    print("Versions", np.__version__, cv2.__version__, sklearn.__version__, flush=True)
    require(hashlib.sha256(path.read_bytes()).hexdigest() == ARCHIVE, "Wrong dataset archive")
    with ZipFile(path) as archive:
        files = [name for split in ("train", "valid") for name in sorted(archive.namelist())
                 if name.startswith(f"{split}/{split}/images/") and name.endswith(".jpg")]
        require(len(files) == len(set(files)) == 1800, "Unexpected archive inventory")
        raw = [archive.read(name) for name in files]
    names = [Path(name).name for name in files]
    y = np.array([Path(name).stem.rsplit("_", 1)[0] for name in names])
    train, held = train_test_split(np.arange(len(y)), random_state=42, stratify=y, test_size=.2)
    fingerprint = hashlib.sha256("\n".join(names[i] for i in held).encode()).hexdigest()
    require(fingerprint == HOLDOUT, "Wrong holdout")
    print("Archive and 360-image holdout matched", flush=True)
    hashes = [hashlib.sha256(b).hexdigest() for b in raw]
    shared = {hashes[i] for i in train} & {hashes[i] for i in held}
    affected = [i for i in held if hashes[i] in shared]
    removed = [i for i in train if hashes[i] in shared]
    print("Shared hashes", len(shared), "training copies", len(removed),
          "affected holdout", len(affected), "unique holdout", len({hashes[i] for i in held}),
          "conflicting labels", sum(len({y[i] for i, h in enumerate(hashes) if h == key}) > 1
                                    for key in shared), flush=True)
    for i in affected:
        matches = [j for j in train if hashes[j] == hashes[i]]
        require(all(raw[i] == raw[j] for j in matches), "Inconsistent duplicate evidence")
        print("Verified matching bytes", names[i], hashes[i], [names[j] for j in matches])
    images = [cv2.imdecode(np.frombuffer(b, dtype=np.uint8), cv2.IMREAD_GRAYSCALE) for b in raw]
    differences = evaluate(images, hashes, y, train, held, [], affected)
    if removed:
        evaluate(images, hashes, y, train, held, removed, [])
    require(not differences, "Investigate reproduction discrepancies")
    from benchmarks.steel_controls import run as controls
    controls(images, list(map(len, raw)), hashes, y, train, held, removed, features)


def evaluate(images, hashes, y, original, held, removed, affected):
    print("Exploratory exclusion" if removed else "Published split", flush=True)
    skip = set(removed)
    train = [i for i in original if i not in skip]
    ids = [f"sample{i}" for i in range(len(y))]
    split = cohort([ids[i] for i in original], [], [ids[i] for i in held], [ids[i] for i in removed])
    plan = dict(schema="image-plan/v1", cohort=split, labels=sorted(set(y.tolist())), ordinal=False,
                truth={ids[i]: str(y[i]) for i in held}, views=list(REFERENCE), minimum=5,
                groups=None, content={ids[i]: h for i, h in enumerate(hashes) if i not in skip},
                draws=1000, seed=42, training={"clean": digest(split["train"])}, resolution=None)
    pin = digest(plan)
    model = RandomForestClassifier(n_estimators=250, class_weight="balanced_subsample",
                                   random_state=42, n_jobs=2)
    model.fit(np.stack([features(images[i]) for i in train]), y[train])
    predictions = {}
    for arm in REFERENCE:
        matrix = np.stack([features(transform(images[i], arm, int(i))) for i in held])
        predictions[arm] = model.predict(matrix)
    text = io.StringIO()
    writer = csv.writer(text)
    writer.writerow(["image_id", "true_label", *REFERENCE])
    for j, i in enumerate(held):
        writer.writerow([ids[i], y[i], *(predictions[k][j] for k in REFERENCE)])
    report = review(text.getvalue().encode(), plan, expect_plan=pin, diagnose_overlap=True)
    require(set(report["overlap"].get("test", [])) == {ids[i] for i in affected},
            "Independent overlap check disagrees")
    print("Split check", report["split_check"], "eligible", report["eligible"])
    differences = []
    for arm, pred in predictions.items():
        scores = report["overall"][arm]
        accuracy = float(Fraction(scores["accuracy"]))
        f1 = float(Fraction(scores["macro_f1"]))
        require(abs(accuracy - accuracy_score(y[held], pred)) < 1e-12 and
                abs(f1 - f1_score(y[held], pred, average="macro")) < 1e-12,
                "Independent score disagreement")
        flips = report["paired"].get(arm, {}).get("flips", 0)
        require(flips == int((pred != predictions["clean"]).sum()), "Flip mismatch")
        observed = (round(accuracy*360), round(f1, 6), flips)
        if not removed and observed != REFERENCE[arm]:
            differences.append(arm)
        change = report["paired"].get(arm, {})
        print(arm, observed, "lost", change.get("lost"), "gained", change.get("gained"),
              "interval", change.get("interval"))
    print("Report", report["sha256"], "reference comparison",
          "exploratory only" if removed else json.dumps(differences))
    return differences


if __name__ == "__main__":
    run(Path(sys.argv[1]))
