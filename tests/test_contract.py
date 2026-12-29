"""Catch public call-shape changes against the v0.8.0 baseline."""
import inspect
import json
import unittest
from pathlib import Path

import trialgate
from trialgate import integrations, sdk

BASELINE = Path(__file__).with_name("api-v080.json")


def contract():
    functions = {}
    for module, names in (
        (trialgate, "assess lock replay"),
        (sdk, "fingerprint paired_pin paired replay inspect numeric forecast outcome calibrate"),
        (sdk.Result, "summary require_pass"),
        (integrations, "sklearn_predictions tracker_tags log_mlflow"),
    ):
        for name in names.split():
            parameters = inspect.signature(getattr(module, name)).parameters.values()
            functions[f"{module.__name__}.{name}"] = [
                str(p.replace(annotation=inspect.Parameter.empty)) + "/" + p.kind.name
                for p in parameters
            ]
    return functions


class Compatibility(unittest.TestCase):
    def test_signatures(self):
        self.assertEqual(contract(), json.loads(BASELINE.read_text()))
        self.assertTrue({"lock", "assess", "replay", "__version__"} <= set(trialgate.__all__))
        self.assertTrue(issubclass(sdk.InputError, ValueError))
        self.assertTrue(issubclass(sdk.GateError, RuntimeError))

    def test_file_api(self):
        from trialgate import streaming

        for function, names in (
            (streaming.paired_pin, ["policy", "targets"]),
            (streaming.paired, ["policy", "targets", "predictions", "expect_policy", "expect_report"]),
            (integrations.log_mlflow_verified, ["result", "client", "run_id"]),
        ):
            parameters = inspect.signature(function).parameters
            self.assertEqual(list(parameters), names)
            for name, param in parameters.items():
                keyword = name in {"expect_policy", "expect_report", "client", "run_id"}
                self.assertEqual(param.kind, inspect.Parameter.KEYWORD_ONLY if keyword else
                                 inspect.Parameter.POSITIONAL_OR_KEYWORD)
                self.assertIs(param.default, None if name == "expect_report" else inspect.Parameter.empty)

    def test_pinned_result(self):
        path = BASELINE.parents[1] / "examples"
        result = sdk.paired((path / "mae.json").read_text(),
                            targets=(path / "targets.csv").read_text(),
                            predictions=(path / "predictions.csv").read_text(),
                            expect_policy="98be138a3a84c917ecc49ec1c20edb43801d8defc6edb0727789e665f78ce668")
        self.assertEqual(result.summary(), dict(kind="paired", status="VERIFIED", gate="PASS",
                                                sha256="d8c71043ee18a2b3b70dec8d82dc64c5b94c69d77c2f05ce1ee39a58398df1f5"))
        self.assertEqual(result.report, sdk.replay(result.report, expect_bundle=result.sha256).report)
