"""Numerical parity and benchmark contracts, without timing assertions on shared CI."""
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
from random import Random
from struct import pack
from tempfile import TemporaryDirectory
from unittest import TestCase
from types import SimpleNamespace
from unittest.mock import patch

from benchmarks.forward import EchoState, _checkpoint_encoder, run
from benchmarks.performance import _prepare, measure
from trialgate.retrospective import player_gameweek
from trialgate.uncertainty import paired_drop


class Performance(TestCase):
    def test_checkpoint_order_and_domain(self):
        encode = _checkpoint_encoder(1, "binary64-v1")
        states = {"candidate": [1.0], "esn": [2.0]}
        weights = {"candidate": [3.0, 4.0], "esn": [5.0, 6.0]}
        expected = sha256(b"trialgate/forward/binary64-v1\0"+pack(">I6d", 1, 1, 2, 3, 4, 5, 6))
        self.assertEqual(encode(states, weights), expected.hexdigest())
        with self.assertRaises(ValueError):
            _checkpoint_encoder(1, "unknown")

    def test_capture_preserves_predictions_and_every_boundary(self):
        data = [float(i % 7) for i in range(90)]
        for mode in ("persistent", "cold"):
            args = dict(start=40, season=7, seed=19, candidate_factory=lambda seed: EchoState(seed, 8),
                        width=8, washout=7, mode=mode)
            original = run(data, **args)
            legacy = run(data, capture=True, **args)
            binary = run(data, capture=True, encoding="binary64-v1", **args)
            for key in original:
                self.assertEqual(original[key], legacy[key])
                self.assertEqual(original[key], binary[key])
            self.assertEqual(len(binary["scoring_states"]), 44)
            self.assertNotEqual(legacy["boundary_sha256"], binary["boundary_sha256"])
            changed = run(data[:-1]+[100.0], capture=True, encoding="binary64-v1", **args)
            self.assertEqual(changed["scoring_states"][:-1], binary["scoring_states"][:-1])
            self.assertNotEqual(changed["scoring_states"][-1], binary["scoring_states"][-1])

    def test_top_ten_tie_order_and_missing(self):
        raw = ("player,gameweek,prediction,actual,baseline,played\n" +
               "".join(f"a,{i},2,0,1,1\n" for i in range(1, 40)) +
               "a,40,,1,0,\n").encode()
        report = player_gameweek(raw, rolling_five=True).report
        self.assertEqual([v["record"] for v in report["largest_errors"]], list(range(40, 30, -1)))
        self.assertEqual(report["diagnostics"]["participation"]["unknown"], {"complete": 0})

    def test_grouped_draws_match_reference(self):
        groups = {str(i): str(i % 7) for i in range(38)}
        a = {k: int(k) % 3 == 0 for k in groups}
        b = {k: int(k) % 4 == 0 for k in groups}
        result = paired_drop(a, b, groups, minimum=2, seed=41, draws=200)
        rng = Random(41)
        names = sorted(set(groups.values()))
        values = []
        for _ in range(200):
            sample = [rng.choice(names) for _ in names]
            shifts = [a[k]-b[k] for g in sample for k in groups if groups[k] == g]
            values.append(Fraction(sum(shifts), len(shifts)))
        values.sort()
        self.assertEqual(result["interval"], [str(values[4]), str(values[194])])

    def test_small_workloads(self):
        for case in ("stream:20", "history:20", "groups:20:2:200", "coverage:20",
                     "images:20", "replay:2", "forward:100:binary"):
            with self.subTest(case=case), TemporaryDirectory() as tmp:
                worker = _prepare(case, Path(tmp))
                self.assertEqual(worker(), worker())

    def test_changed_report_rejected(self):
        with patch("benchmarks.performance.subprocess.run") as proc:
            proc.side_effect = [SimpleNamespace(stdout='{"digest":"a"}'),
                                SimpleNamespace(stdout='{"digest":"b"}')]
            with self.assertRaisesRegex(ValueError, "Output changed"):
                measure("history:10", {"current": Path.cwd()}, 2)
