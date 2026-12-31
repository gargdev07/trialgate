"""Small deterministic training-budget example with no external data."""
from collections import Counter, defaultdict

from trialgate.controls import study
from trialgate.core import digest


def fit(features, targets, views, seed):
    counts = defaultdict(Counter)
    for key, category in features.items():
        counts[category][targets[key]] += 1
    return {key: {"clean": counts[row["clean"]].most_common(1)[0][0]}
            for key, row in views.items()}


def example():
    def row(i):
        return dict(group=f"subject{i}", target=str(i % 2), stratum="demo",
                    metadata="camera"+str(i % 3), views={"clean": i % 2})

    return study({str(i): row(i) for i in range(24)}, {str(i): row(i) for i in range(24, 36)},
                 labels=["0", "1"], fit_predict=fit, config_sha256=digest("synthetic-lookup-v1"),
                 seed=42, minimum=3, draws=5, metadata_draws=99)


if __name__ == "__main__":
    result = example()
    for arm, budget in result["budgets"].items():
        print(arm, "fits", budget["draws"]+1, "minimum p", budget["minimum_p"], budget["purpose"])
    print("Eligible for release", result["eligible"])
