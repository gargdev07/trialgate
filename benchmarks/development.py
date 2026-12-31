"""Chronological development-only selection for fixed ESN comparators."""
from math import fsum, sqrt
from time import perf_counter

from benchmarks.forward import EchoState, SparseESN, run
from trialgate.core import digest, require


def select(prefix, *, expect_prefix, settings, seed, season=24, washout=24):
    """Reserve the second half for four expanding-window folds. No test data argument."""
    require(digest(prefix) == expect_prefix and len(prefix) % 8 == 0, "Invalid development prefix")
    require(type(settings) is list and 2 <= len(settings) <= 12 and
            all(type(s) is dict and set(s) == {"family", "params"}
                and type(s["params"]) is dict and "width" not in s["params"]
                for s in settings) and {s["family"] for s in settings} == {"cyclic", "sparse"}
            and len(set(map(digest, settings))) == len(settings), "Invalid comparator grid")
    size = len(prefix)//8
    require(size > washout >= 0 and season <= size*4, "Insufficient development observations")
    trials = []
    for spec in settings:
        cls = EchoState if spec["family"] == "cyclic" else SparseESN

        def factory(initial):
            return cls(initial, width=128, **spec["params"])

        scores = []
        started = perf_counter()
        for split in range(4*size, len(prefix), size):
            stop = split+size
            # Use the same readout path as the one-step comparison. The other
            # reservoir is an unused control, never the experimental candidate.
            result = run(prefix[:stop], start=split, season=season, seed=seed, mode="persistent",
                         washout=washout, candidate_factory=EchoState, reference_factory=factory)
            values = result["predictions"]["esn"]
            actual = prefix[result["first"]:stop]
            require(len(values) == len(actual) == size-washout, "Unmatched development fold")
            scores.append(sqrt(fsum((a-b)**2 for a, b in zip(actual, values))/len(actual)))
        trials.append(dict(spec=spec, folds=scores, mean=fsum(scores)/4,
                           seconds=perf_counter()-started))
    winner = min(trials, key=lambda t: (t["mean"], digest(t["spec"])))
    selection = dict(prefix_sha256=expect_prefix, settings_sha256=digest(settings), seed=seed,
                     season=season, washout=washout, selected=winner["spec"])
    return dict(eligible=False, selection=selection, selection_sha256=digest(selection), trials=trials)
