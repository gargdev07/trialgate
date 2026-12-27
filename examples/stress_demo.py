"""Generate small grayscale images with class-correlated camera metadata."""
import csv
import hashlib
import sys
from pathlib import Path

from trialgate.stress import paired_predictions


def classify(image):
    return "stripe" if image[0][0] > image[0][1] else "plain"


def generate(destination):
    destination.mkdir(parents=True, exist_ok=False)
    test = {}
    with (destination / "cases.csv").open("x", newline="", encoding="utf8") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow("split,sample,entity,group,sha256,subgroup,metadata,target".split(","))
        for index in range(24):
            split = "train" if index < 12 else "test"
            sample = f"img{index}"
            stripe = index % 2 == 1
            pixels = [[240, 10] if stripe else [125, 125], [index, 0]]
            sha = hashlib.sha256(bytes(pixels[0] + pixels[1])).hexdigest()
            writer.writerow([split, sample, f"item{index}", f"batch{index // 4}", sha,
                             f"site{index // 2 % 2}", "camA" if stripe else "camB",
                             "stripe" if stripe else "plain"])
            if split == "test":
                test[sample] = pixels
    (destination / "predictions.csv").write_text(
        paired_predictions(test, classify), encoding="utf8", newline="\n"
    )


if __name__ == "__main__":
    generate(Path(sys.argv[1]))
