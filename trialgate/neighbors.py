"""Optional exact Manhattan-distance-one search for fixed-width byte vectors."""
import csv
import hashlib
import io
import re

from .core import require


def adjacent_vectors(splits, text):
    """Find one training neighbor per affected test ID without comparing all pairs."""
    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    require(next(reader, None) == ["split", "sample", "hex"], "Expected split,sample,hex")
    expected = {(part, sample) for part, cases in splits.items() for sample in cases}
    training, tests = {}, {}
    width = None
    for row in reader:
        require(len(row) == 3, "Malformed vector record")
        part, sample, raw = row
        require((part, sample) in expected, "Unexpected or repeated vector")
        expected.remove((part, sample))
        require(re.fullmatch(r"(?:[0-9a-f]{2}){1,256}", raw), "Expected 1 to 256 bytes in hex")
        vector = bytes.fromhex(raw)
        width = width or len(vector)
        require(len(vector) == width, "Inconsistent vector width")
        require(hashlib.sha256(vector).hexdigest() == splits[part][sample]["sha256"],
                f"Vector digest mismatch for {part}/{sample}")
        if part == "train":
            training[vector] = min(sample, training.get(vector, sample))
        else:
            tests[sample] = vector
    require(not expected, "Incomplete vector coverage")
    matches = {}
    for sample, vector in sorted(tests.items()):
        for index, value in enumerate(vector):
            for other in (value - 1, value + 1):
                if 0 <= other <= 255:
                    candidate = vector[:index] + bytes([other]) + vector[index + 1:]
                    if candidate in training:
                        matches[sample] = dict(train=training[candidate], coordinate=index)
                        break
            if sample in matches:
                break
    return matches
