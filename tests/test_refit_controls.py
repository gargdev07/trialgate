import csv
import hashlib
import io
import unittest

from benchmarks.adapter_check import check
from examples.refit_demo import example
from tests.test_studies import samples, fit
from trialgate import controls, images
from trialgate.core import digest


class Refits(unittest.TestCase):
    def test_demo(self):
        report = example()
        self.assertEqual(report["overall"]["clean"]["accuracy"], "1")
        self.assertEqual(report["budgets"]["metadata"]["draws"], 99)
        self.assertFalse(report["eligible"])

    def test_split_budgets_and_shared_labels(self):
        expensive, cheap = [], []

        def model(x, y, views, seed):
            expensive.append(y)
            return fit(x, y, views, seed)

        def metadata(x, y, held, seed):
            cheap.append(y)
            return {k: "0" for k in held}

        cfg = dict(labels=["0", "1"], seed=7, config_sha256=digest("model"),
                   metadata_config_sha256=digest("file"), minimum=2, draws=5, metadata_draws=99,
                   fit_predict=model, metadata_fit=metadata)
        train, test = samples()
        for row in test.values():
            del row["views"]["half"]
        report = controls.study(train, test, **cfg)
        self.assertEqual((len(expensive), len(cheap)), (6, 100))
        self.assertEqual(expensive, cheap[:6])
        self.assertFalse(report["eligible"])
        self.assertEqual(report["budgets"]["full"]["minimum_p"], "1/6")
        self.assertEqual(report["budgets"]["metadata"]["minimum_p"], "1/100")
        self.assertEqual(report["budgets"]["metadata"]["upper_tail"], "1")
        self.assertEqual(report["budgets"]["full"]["purpose"], "screen")
        self.assertEqual(report["paired"], {})
        self.assertEqual(controls.study(train, test, **cfg), report)

    def test_invalid_and_legacy(self):
        opts = dict(labels=["0","1"], fit_predict=fit, config_sha256=digest("test"), minimum=3, seed=2)
        self.assertEqual(controls.study(*samples(), **opts)["schema"], "training-controls/v1")
        for key, value in [("draws", 0), ("draws", True), ("metadata_draws", -1),
                           ("metadata_draws", 10000), ("metadata_fit", fit)]:
            with self.assertRaises(ValueError):
                controls.study(*samples(), **opts, **{key: value})
        report = controls.study(*samples(), draws=1, metadata_draws=4, **opts)
        self.assertEqual(report["budgets"]["metadata"]["minimum_p"], "1/5")
        self.assertEqual(report["budgets"]["full"]["minimum_p"], "1/2")


class ImageExport(unittest.TestCase):
    def setUp(self):
        self.keys = [f"i{i}" for i in range(366)]
        removed = [f"duplicate{i}" for i in range(49)]
        self.pool = images.cohort(["a", "b", *removed], ["v"], self.keys, removed)
        self.rows = [[k, str(i%5), str(i%5), "0", "1050x1050"] for i,k in enumerate(self.keys)]
        pin = digest(["a","b"])
        self.settings = dict(expect_inventory=digest(self.pool), full_train_sha256=pin,
                             metadata_train_sha256=pin, labels=list("01234"), minimum=5)

    def audit(self):
        buf = io.StringIO()
        csv.writer(buf).writerows([images.HEADER, *self.rows])
        raw = buf.getvalue().encode("utf-8-sig")
        result = images.reconcile(raw, self.pool, **self.settings)
        self.assertEqual(result["source_sha256"], hashlib.sha256(raw).hexdigest())
        return result

    def test_complete_and_sparse(self):
        self.rows[-1][-1] = "small"
        report = self.audit()
        self.assertEqual(report["images"], 366)
        self.assertEqual(report["excluded"], 49)
        self.assertEqual(report["overall"]["full"]["qwk"], "1")
        self.assertEqual(report["patient_independence"], "unknown")
        self.assertEqual(len(report["by_resolution"]["small"]["full"]["underpowered"]), 5)
        self.assertFalse(report["eligible"])

    def test_unpaired(self):
        self.rows.pop()
        with self.assertRaises(ValueError):
            self.audit()
        self.rows.append(self.rows[0])
        with self.assertRaises(ValueError):
            self.audit()

    def test_training_pool(self):
        self.settings["metadata_train_sha256"] = digest(["a"])
        with self.assertRaises(ValueError):
            self.audit()
        with self.assertRaises(ValueError):
            images.cohort(["a","b"], [], ["b"], [])


class FeatureCheck(unittest.TestCase):
    def test_adapter_parity_and_tamper(self):
        plan = dict(schema="adapter/v1", seed=1, width=2, artifact_sha256=digest("synthetic"),
                    inputs=[0, 1, 2], atol=1e-9, rtol=1e-9)
        trace = dict(plan_sha256=digest(plan), states=[[0,0],[1,1],[2,4]])

        def compare():
            return check(lambda seed: lambda v: (v,v*v), plan, trace, expect_plan=digest(plan),
                         expect_trace=digest(trace))

        self.assertEqual(compare()["status"], "MATCH")
        trace["states"][1][1] = 0
        self.assertEqual(compare()["first"]["step"], 1)
        self.assertEqual(compare()["first"]["feature"], 1)
        trace["states"].pop()
        with self.assertRaises(ValueError):
            compare()
