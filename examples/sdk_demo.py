"""Audit a separately exported answer key without starting a subprocess."""
from pathlib import Path

from trialgate import sdk

PIN = "98be138a3a84c917ecc49ec1c20edb43801d8defc6edb0727789e665f78ce668"


def main():
    root = Path(__file__).resolve().parent
    result = sdk.paired(
        (root / "mae.json").read_text(encoding="utf8"),
        targets=(root / "targets.csv").read_text(encoding="utf8"),
        predictions=(root / "predictions.csv").read_text(encoding="utf8"),
        expect_policy=PIN,
    )
    print(result.summary())
    result.require_pass()
    replay = sdk.replay(result.report, expect_bundle=result.sha256)
    replay.require_pass()


if __name__ == "__main__":
    main()
