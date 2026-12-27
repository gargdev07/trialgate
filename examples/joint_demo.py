"""Generate a joint-only relationship and a deterministic predictor."""
from hashlib import sha256
from pathlib import Path
import sys

from trialgate.diagnostics import CASES
from trialgate.reliance import export


def generate(folder):
    folder.mkdir(parents=True, exist_ok=False)
    cases = [",".join(CASES)]
    features = ["split,sample,cat:channel,cat:device"]
    outputs = ["sample,clean,degraded"]
    for i in range(128):
        part = "train" if i < 64 else "test"
        channel, device = i//2 % 2, i % 2
        label = channel ^ device
        digest = sha256(f"demo/{i}".encode()).hexdigest()
        cases.append(f"{part},{i},{i},{i},{digest},{channel},base,{label}")
        features.append(f"{part},{i},{channel},{device}")
        if part == "test":
            outputs.append(f"{i},{label},{label}")

    def predict(batch):
        return {key: str(int(row["channel"]) ^ int(row["device"])) for key, row in batch.items()}

    text = "\n".join(features)
    evidence = export(text, ["channel", "device"], "demo-xor", predict)
    files = {"cases.csv": "\n".join(cases), "features.csv": text,
             "predictions.csv": "\n".join(outputs), "runs.json": evidence}
    for name, data in files.items():
        (folder / name).write_text(data, encoding="utf8", newline="\n")


if __name__ == "__main__":
    generate(Path(sys.argv[1]))
