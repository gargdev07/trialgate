"""Adversarial evidence checks with small synthetic hourly receipts."""
import unittest
from copy import deepcopy
from unittest.mock import patch

from benchmarks.sealed import BASELINES, audit
from trialgate.core import digest


def fixture():
    def hour(i):
        return f"2026-01-01T{i:02}:00:00Z"

    manifest = dict(frozen_at=hour(0), prefix_end=hour(0), mode="persistent", washout=1,
                    prefix_sha256=digest("prefix"), artifact_sha256=digest("model"),
                    settings_sha256=digest("settings"), initial_state_sha256=digest(1))
    plan = dict(schema="fixed-comparison/v1", seeds=["fixed"], block=2, min_blocks=3,
                seed=42, timestamps=[hour(i) for i in range(2, 6)], mode="persistent",
                candidate="candidate", reference="esn", margin=0.05, baselines=BASELINES.copy(),
                manifest_sha256=digest(manifest), horizon_seconds=3600)
    receipts = [dict(target=hour(i), issued=hour(i-1), sealed=hour(i-1), available=hour(i),
                     features_available=hour(i-1), before=digest(i-1), after=digest(i),
                     values=dict(candidate=1, esn=2, **dict.fromkeys(BASELINES, 3)),
                     plan_sha256=digest(plan)) for i in range(2, 6)]
    return plan, manifest, receipts, dict.fromkeys(plan["timestamps"], 1)


def check(plan, manifest, rows, actuals):
    return audit(plan, manifest, rows, actuals, expect_plan=digest(plan),
                 expect_receipts=digest(rows), expect_actuals=digest(actuals))


class Sealed(unittest.TestCase):
    def test_small_window_cannot_claim_advantage(self):
        report = check(*fixture())
        self.assertEqual(report["independent_scores"], 6)
        self.assertFalse(report["eligible"])
        self.assertEqual(report["comparison"]["finding"], "INSUFFICIENT")

    def test_semantic_faults_even_with_fresh_pins(self):
        p, m, rows, y = fixture()
        for field, replacement in (
                ("target", rows[1]["target"]), ("sealed", rows[0]["target"]),
                ("features_available", rows[0]["target"]), ("available", rows[1]["target"]),
                ("before", digest(9)), ("after", digest(9)), ("values", {"candidate": 1}),
                ("plan_sha256", digest("other"))):
            bad = deepcopy(rows)
            bad[0][field] = replacement
            with self.subTest(field=field), self.assertRaises(ValueError):
                check(p, m, bad, y)
        with self.assertRaises(ValueError):
            check(p, m, rows[:-1], y)
        with self.assertRaises(ValueError):
            check(p, dict(m, prefix_sha256=digest("future")), rows, y)

    def test_external_pin_and_independent_scorer(self):
        p, m, rows, y = fixture()
        pin = digest(rows)
        rows[0]["values"]["candidate"] = 2
        with self.assertRaises(ValueError):
            audit(p, m, rows, y, expect_plan=digest(p), expect_receipts=pin, expect_actuals=digest(y))
        with patch("benchmarks.sealed.compare", return_value={"mean_rmse": {"candidate": 0}}):
            with self.assertRaisesRegex(ValueError, "RMSE mismatch"):
                check(p, m, rows, y)

    def test_state_chain_and_last_target_isolation(self):
        from benchmarks.forward import EchoState, run
        values = [float(i % 7) for i in range(65)]
        kwargs = dict(start=35, washout=5, season=7, candidate_factory=EchoState,
                      seed=4, mode="persistent", capture=True)
        original = run(values, **kwargs)
        values[-1] += 7
        changed = run(values, **kwargs)
        self.assertEqual(len(original["scoring_states"]), 26)
        self.assertEqual(original["predictions"], changed["predictions"])
        self.assertEqual(original["scoring_states"][:-1], changed["scoring_states"][:-1])
        self.assertNotEqual(original["scoring_states"][-1], changed["scoring_states"][-1])


class Development(unittest.TestCase):
    def test_prefix_only_selection(self):
        from benchmarks.development import select
        prefix = [float(i % 7) for i in range(80)]
        options = [dict(family="cyclic", params={}), dict(family="sparse", params={"fan_in": 4})]
        kwargs = dict(settings=options, seed=0, expect_prefix=digest(prefix), washout=2)
        first = select(prefix, **kwargs)
        self.assertEqual(first["selection_sha256"], select(prefix, **kwargs)["selection_sha256"])
        self.assertTrue(all(len(t["folds"]) == 4 for t in first["trials"]))
        with self.assertRaises(ValueError):
            select(prefix + [0] * 8, **kwargs)
        with self.assertRaises(ValueError):
            select(prefix, **dict(kwargs, settings=options * 7))
