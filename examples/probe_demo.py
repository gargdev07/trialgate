"""Correlated fields and a probability shift with no hard-label flips."""
from hashlib import sha256
from pathlib import Path
import sys

from trialgate.diagnostics import CASES
from trialgate.probe import export


def predict(batch):
    # Same predicted class, different confidence as the measurement changes.
    result = {}
    for sample, row in batch.items():
        p = .55 + .05*int(row["level"])
        result[sample] = {"0": p, "1": 1-p}
    return result


def generate(folder):
    folder.mkdir(parents=True, exist_ok=False)
    cases = [",".join(CASES)]
    features = ["split,sample,num:level,cat:device"]
    predictions = ["sample,clean,degraded"]
    for i in range(96):
        part = "train" if i < 48 else "test"
        level = i % 4
        device = "low" if level < 2 else "high"
        total = sha256(f"probe/{i}".encode()).hexdigest()
        label = (i//4) % 2
        cases.append(f"{part},{i},{i},{i},{total},{device},base,{label}")
        features.append(f"{part},{i},{level},{device}")
        if part == "test":
            predictions.append(f"{i},0,0")
    inventory = "\n".join(cases)
    fields = "\n".join(features)
    evidence = export(inventory, fields, ["level"], ["device"], "fixed", predict)
    files = {"cases.csv": inventory, "features.csv": fields,
             "predictions.csv": "\n".join(predictions), "probe.json": evidence}
    for name, text in files.items():
        (folder/name).write_text(text, encoding="utf8", newline="\n")


if __name__ == "__main__":
    generate(Path(sys.argv[1]))
