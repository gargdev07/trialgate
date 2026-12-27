"""Bounded Manhattan neighbor search for fixed-width byte vectors."""
import csv
import hashlib
import io
import re

from .core import require


def adjacent_vectors(splits, text, radius=1):
    """Use indexed one-step lookup before optional bounded two-step comparisons."""
    require(type(radius) is int and radius in (1, 2), "Expected radius 1 or 2")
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
    if radius == 2:
        require(len(training)*len(tests)*(width or 0) <= 60_000_000, "Radius two work limit")
        ordered = sorted(training.items(), key=lambda pair: pair[1])
        for sample, vector in sorted(tests.items()):
            if sample in matches:
                matches[sample]["distance"] = 1
                continue
            for candidate, key in ordered:
                total = 0
                for a, b in zip(candidate, vector):
                    total += abs(a-b)
                    if total > 2:
                        break
                if total == 2:
                    coords = [i for i, (a, b) in enumerate(zip(candidate, vector)) if a != b]
                    matches[sample] = dict(train=key, distance=2, coordinates=coords)
                    break
    return matches
