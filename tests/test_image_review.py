import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from trialgate.__main__ import main
from trialgate.core import digest
from trialgate.images import cohort
from trialgate.image_review import review


def fixture():
    split = cohort(["training", "copy"], ["val"], list("abcd"), ["copy"])
    plan = dict(schema="image-plan/v1", cohort=split, labels=["0", "1", "2"], ordinal=False,
                truth=dict(zip("abcd", "0012")), views=["clean", "contrast"], minimum=2,
                groups=None, content={k: digest(k) for k in ["training", "val", *"abcd"]},
                draws=200, seed=42, training={"clean": digest(split["train"])},
                resolution=dict(zip("abcd", ["small", "large"] * 2)))
    raw = b"image_id,true_label,clean,contrast\na,0,0,1\nb,0,1,2\nc,1,2,1\nd,2,2,0\n"
    return raw, plan


class PairedImages(unittest.TestCase):
    def test_flips_include_wrong_to_wrong(self):
        raw, plan = fixture()
        result = review(raw, plan, expect_plan=digest(plan))
        change = result["paired"]["contrast"]
        self.assertEqual((change["flips"], change["lost"], change["gained"]), (4, 2, 1))
        self.assertEqual(change["drop"], "1/4")
        self.assertIsNone(change["by_class"]["2"]["recall_drop"])
        self.assertNotIn("qwk", result["overall"]["clean"])
        self.assertEqual(result["by_resolution"]["small"]["clean"]["underpowered"], plan["labels"])
        self.assertFalse(result["eligible"])

    def test_ordinal_metadata(self):
        raw, plan = fixture()
        plan["ordinal"] = True
        plan["views"][1] = "metadata"
        plan["training"]["metadata"] = plan["training"]["clean"]
        raw = raw.replace(b"contrast", b"metadata")
        result = review(raw, plan, expect_plan=digest(plan))
        self.assertIn("qwk", result["overall"]["metadata"])
        self.assertEqual(result["patient_independence"], "unverified")
        plan["training"]["metadata"] = digest("wrong")
        with self.assertRaises(ValueError):
            review(raw, plan, expect_plan=digest(plan))

    def test_corrupt_exports(self):
        raw, plan = fixture()
        for bad in (raw.replace(b"a,0", b"a,1"), raw.replace(b"d,2", b"c,2"),
                    raw.replace(b",contrast", b",blur"), raw[:-8], raw.replace(b",1\n", b",\n")):
            with self.subTest(raw=bad), self.assertRaises(ValueError):
                review(bad, plan, expect_plan=digest(plan))
        with self.assertRaises(ValueError):
            review(raw, plan, expect_plan="0"*64)

    def test_overlap_and_incomplete_maps(self):
        raw, plan = fixture()
        for key in ("content", "groups"):
            values = dict(plan["content"])
            values["a"] = values["training"]
            for bad in (values, {"a": "bad"}):
                study = dict(plan, **{key: bad})
                with self.assertRaises(ValueError):
                    review(raw, study, expect_plan=digest(study))

    def test_cli(self):
        raw, plan = fixture()
        with TemporaryDirectory() as folder:
            config, data, out = (Path(folder)/n for n in ("plan.json", "data.csv", "out.json"))
            config.write_text(json.dumps(plan))
            data.write_bytes(raw)
            args = ["images", str(config), str(data), "--expect-plan", digest(plan), "-o", str(out)]
            self.assertEqual(main(args), 2)
            self.assertEqual(json.loads(out.read_text()), review(raw, plan, expect_plan=digest(plan)))
            self.assertEqual(main(args), 3)


class ShuffleControls(unittest.TestCase):
    def test_metric_and_budget(self):
        from tests.test_studies import fit, samples
        from trialgate.controls import study
        for metric in ("macro_f1", "qwk"):
            result = study(*samples(), labels=["0", "1"], seed=7, minimum=2,
                           fit_predict=fit, config_sha256=digest("model"),
                           draws=5, metadata_draws=99, permutation_metric=metric)
            self.assertNotIn("null_hits", result)
            for name, n in (("full", 5), ("metadata", 99)):
                budget = result["budgets"][name]
                self.assertEqual(budget["metric"], metric)
                self.assertEqual(budget["observed"], "1")
                self.assertEqual(len(budget["null_scores"]), n)
                self.assertEqual(budget["minimum_p"], f"1/{n+1}")

    def test_failed_refit_does_not_shrink_denominator(self):
        from tests.test_studies import fit, samples
        from trialgate.controls import study
        calls = []

        def failing(*args):
            calls.append(None)
            if len(calls) == 3:
                raise RuntimeError("missing fit")
            return fit(*args)

        with self.assertRaisesRegex(ValueError, "refit 2 of 5"):
            study(*samples(), labels=["0", "1"], seed=7, minimum=2,
                  fit_predict=failing, config_sha256=digest("model"), draws=5)


class DuplicateReview(unittest.TestCase):
    def test_overlap_is_always_visible(self):
        raw, plan = fixture()
        plan["content"]["b"] = plan["content"]["training"]
        report = review(raw, plan, expect_plan=digest(plan), diagnose_overlap=True)
        self.assertEqual(report["overlap"]["test"], ["b"])
        self.assertEqual(report["split_check"], "OVERLAP")
        self.assertFalse(report["eligible"])

    def test_screen_does_not_remove_images(self):
        from trialgate.image_review import similar_pairs
        _, plan = fixture()
        hashes = dict.fromkeys(plan["content"], "f"*16)
        hashes["a"] = "f"*15 + "e"
        before = digest(plan)
        report = similar_pairs(plan["cohort"], hashes, max_distance=1, limit=2)
        self.assertEqual(report["candidates"], 9)
        self.assertTrue(report["truncated"])
        self.assertEqual(digest(plan), before)
        with self.assertRaises(ValueError):
            similar_pairs(plan["cohort"], {}, max_distance=1)
