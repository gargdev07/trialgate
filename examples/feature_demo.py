"""Generate repeated measurements with varying labels and one planted field."""
import hashlib
import sys
from pathlib import Path
from random import Random

from trialgate.diagnostics import CASES


def generate(folder):
    folder.mkdir(parents=True, exist_ok=False)
    rng = Random(504)
    cases = [",".join(CASES)]
    predictions = ["sample,clean,degraded"]
    fields = ["split,sample,num:duration,cat:channel,num:noise"]
    for i in range(192):
        group = i//4
        split = "train" if group < 24 else "test"
        label = i % 2
        digest = hashlib.sha256(f"demo-{i}".encode()).hexdigest()
        cases.append(f"{split},{i},{group},{group},{digest},{group%2},base,{label}")
        duration = 50*label + rng.randrange(20)
        fields.append(f"{split},{i},{duration},c{group%3},{rng.randrange(100)}")
        if split == "test":
            predictions.append(f"{i},0,0")
    for name, lines in (("cases", cases), ("predictions", predictions), ("features", fields)):
        (folder / f"{name}.csv").write_text("\n".join(lines)+"\n", encoding="utf8", newline="\n")


if __name__ == "__main__":
    generate(Path(sys.argv[1]))
