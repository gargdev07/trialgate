"""Paired descriptive uncertainty for independent experimental units."""
from fractions import Fraction
from math import lcm
from random import Random


def mean_delta_interval(pairs, draws=2000, seed=42):
    """Percentile interval using whole pairs, with a deterministic sampling order."""
    values = [Fraction(row["delta"]) for row in sorted(pairs, key=lambda row: row["unit"])]
    n = len(values)
    if n < 2 or n > 2000:
        return None
    # Input scores are finite decimals. Scale once and resample integers exactly.
    scale = lcm(*(x.denominator for x in values))
    ticks = [int(x * scale) for x in values]
    rng = Random(seed)
    totals = sorted(sum(ticks[int(rng.random() * n)] for _ in range(n)) for _ in range(draws))
    return {
        "method": "paired-percentile-nearest-rank",
        "draws": draws,
        "seed": seed,
        "lower": str(Fraction(totals[(draws - 1) // 40], scale * n)),
        "upper": str(Fraction(totals[(39 * draws - 1) // 40], scale * n)),
    }
