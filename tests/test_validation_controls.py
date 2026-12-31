import csv
import io
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from benchmarks.forward import SparseESN, run
from examples.forecast_demo import generate
from tests.test_studies import compare, fit, samples, series
from trialgate import ci, controls, sdk, sources
from trialgate.core import digest
from trialgate.uncertainty import binary_auc, paired_drop

ROOT = Path(__file__).resolve().parents[1]/"examples"


class SourceGate(unittest.TestCase):
    def test_independent_baseline(self):
        policy, actuals, predictions = generate()
        arms = {k: predictions[k] for k in policy["baselines"]}
        pin = sources.forecast_pin(actuals, arms)
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            inputs = dict(policy="policy.json", actuals="truth.json", predictions="runs.json")
            for name, obj in zip(inputs.values(), (policy, actuals, predictions)):
                (root/name).write_text(json.dumps(obj), encoding="utf8")
            check = dict(kind="source_forecast", inputs=inputs, pins=dict(policy=digest(policy), source=pin))
            self.assertEqual(ci.evaluate(root, check)["gate"], "PASS")
            first = next(iter(predictions["last"]["rows"].values()))
            first["value"] = "99"
            (root/"runs.json").write_text(json.dumps(predictions), encoding="utf8")
            self.assertEqual(ci.evaluate(root, check)["gate"], "UNKNOWN")
            del check["pins"]["source"]
            with self.assertRaises(ValueError):
                ci.evaluate(root, check)

    def test_paired(self):
        p = (ROOT/"mae.json").read_text()
        targets = (ROOT/"targets.csv").read_text()
        predictions = (ROOT/"predictions.csv").read_text()
        baseline = io.StringIO()
        csv.writer(baseline).writerows(row[:5] for row in csv.reader(io.StringIO(predictions)))
        pin = sources.paired_pin(targets, baseline.getvalue())
        check = dict(kind="source_paired", inputs=dict(policy="mae.json", targets="targets.csv",
                                                       predictions="predictions.csv"),
                     pins=dict(policy=sdk.paired_pin(p, targets), source=pin))
        self.assertEqual(ci.evaluate(ROOT, check)["gate"], "PASS")
        check["pins"]["source"] = "0"*64
        self.assertEqual(ci.evaluate(ROOT, check)["gate"], "UNKNOWN")
        with self.assertRaises(sdk.InputError):
            sources.paired_pin(targets, predictions)


class Studies(unittest.TestCase):
    def test_fixed_time_only(self):
        p, y, x = series()
        p["seeds"] = ["s1"]
        for rows in x.values():
            del rows["s2"]
        with self.assertRaises(ValueError):
            compare(p, y, x)
        p["schema"] = "fixed-comparison/v1"
        result = compare(p, y, x)
        self.assertEqual(result["resampling"], "time_only")
        self.assertEqual(result["interval"], [1, 1])
        self.assertFalse(result["eligible"])

    def test_sparse_esn(self):
        def factory(seed):
            return SparseESN(seed, width=12, fan_in=3, leak=.7)
        x = [i % 7 for i in range(80)]
        kwargs = dict(start=32, season=7, candidate_factory=factory, reference_factory=factory,
                      seed=101, width=12, mode="persistent")
        result = run(x, **kwargs)
        self.assertEqual(result["predictions"]["candidate"], result["predictions"]["esn"])
        self.assertEqual(result, run(x, **kwargs))
        with self.assertRaises(ValueError):
            SparseESN(1, width=3, fan_in=4)
        shared = factory(1)
        kwargs.update(candidate_factory=lambda _: shared, reference_factory=lambda _: shared)
        with self.assertRaises(ValueError):
            run(x, **kwargs)

    def test_auc_and_ties(self):
        g = {str(i): str(i//2) for i in range(24)}
        y = {k: int(v) % 2 for k, v in g.items()}
        for scores, expected in ((y, "1"), ({k: 1-v for k,v in y.items()}, "0"),
                                 (dict.fromkeys(g, 0.5), "1/2")):
            report = binary_auc(y, scores, g, seed=3, minimum=3, draws=200)
            self.assertEqual(report["auc"], expected)
            self.assertEqual(report["interval"], [expected, expected])
        self.assertIsNone(binary_auc(y, y, g, minimum=7, seed=1)["interval"])
        with self.assertRaises(ValueError):
            binary_auc(y, {}, g, minimum=3, seed=1)

    def test_accuracy_cluster_pairing(self):
        g = dict(a="left", b="left", c="right", d="right")
        clean = dict.fromkeys(g, True)
        noisy = dict(a=False, b=True, c=True, d=False)
        report = paired_drop(clean, noisy, g, minimum=2, seed=3)
        self.assertEqual(report["interval"], ["1/2", "1/2"])
        with self.assertRaises(ValueError):
            paired_drop(clean, {}, g, minimum=2, seed=3)
        study = controls.study(*samples(), fit_predict=fit, labels=["0","1"], minimum=2,
                               config_sha256=digest("mode"), seed=9, bootstrap_draws=200)
        self.assertEqual(study["paired"]["half"]["cluster_bootstrap"]["drop"], "1/2")
