import unittest
from copy import deepcopy

from benchmarks.forward import EchoState, run as forward
from trialgate import comparison, controls
from trialgate.core import digest


def samples():
    def sample(i):
        y = str(i % 2)
        return dict(target=y, group=f"subject{i}", stratum="site", metadata="camera"+y,
                    views=dict(clean=i % 2, half=0))
    return ({str(i): sample(i) for i in range(10)}, {str(i): sample(i) for i in range(10, 16)})


def fit(x, y, views, seed):
    modes = {v: max(("0", "1"), key=lambda c: sum(y[i] == c for i in x if x[i] == v))
             for v in set(x.values())}
    return {k: {a: modes[t] for a, t in row.items()} for k, row in views.items()}


def run(data, callback=fit):
    return controls.study(*data, labels=["0", "1"], fit_predict=callback,
                          config_sha256=digest("mode"), seed=7, minimum=4)


class Controls(unittest.TestCase):
    def test_full_retraining_and_support(self):
        calls = []

        def observe(x, y, views, seed):
            calls.append(y)
            return fit(x, y, views, seed)

        data = samples()
        result = run(data, observe)
        self.assertEqual(len(calls), 100)
        self.assertGreater(len(set(map(digest, calls))), 1)
        self.assertEqual(result["overall"]["metadata"]["qwk"], "1")
        self.assertEqual(result["overall"]["clean"]["underpowered"], ["0", "1"])
        self.assertEqual(result["paired"]["half"]["accuracy_drop"], "1/2")
        self.assertEqual(result, run(data))

    def test_invalid_controls(self):
        for key in ("group", "views"):
            data = samples()
            data[1]["10"][key] = "subject0" if key == "group" else {"clean": 0}
            with self.assertRaises(ValueError):
                run(data)
        data = samples()
        for row in data[0].values():
            row["stratum"] = row["target"]
        with self.assertRaises(ValueError):
            run(data)
        with self.assertRaises(ValueError):
            run(samples(), lambda *args: {})


def series():
    times = [f"2026-01-01T0{i}:00:00Z" for i in range(6)]
    plan = dict(schema="comparison/v1", timestamps=times, seeds=["s1", "s2"],
                candidate="candidate", reference="esn", baselines=["lag"], margin=0.1,
                block=2, min_blocks=3, seed=8, mode="cold", manifest_sha256=digest("fixture"),
                horizon_seconds=3600)
    actuals = dict.fromkeys(times, 0)
    predictions = {arm: {s: dict.fromkeys(times, value) for s in plan["seeds"]}
                   for arm, value in (("candidate", 0), ("esn", 1), ("lag", 2))}
    return plan, actuals, predictions


def compare(p, y, predictions):
    return comparison.compare(p, y, predictions, expect_plan=digest(p), expect_actuals=digest(y))


class Comparison(unittest.TestCase):
    def test_forecast_prefix_and_modes(self):
        values = [float(i%7) for i in range(80)]
        kwargs = dict(start=35, season=7, seed=17, candidate_factory=EchoState)
        cold = forward(values, mode="cold", **kwargs)
        warm = forward(values, mode="persistent", **kwargs)
        self.assertNotEqual(cold["initial_readout_sha256"], warm["initial_readout_sha256"])
        self.assertEqual(cold["predictions"]["candidate"], cold["predictions"]["esn"])
        self.assertEqual(cold["predictions"]["seasonal"], values[59:])
        values[-1] += 50
        changed = forward(values, mode="persistent", **kwargs)
        self.assertEqual(warm["predictions"], changed["predictions"])
        self.assertNotEqual(warm["final_readout_sha256"], changed["final_readout_sha256"])

    def test_all_outcomes(self):
        p, y, x = series()
        first = compare(p, y, x)
        self.assertEqual(first["finding"], "ADVANTAGE")
        self.assertEqual(first["interval"], [1, 1])
        self.assertEqual(compare(p, y, x), first)
        x["candidate"] = deepcopy(x["lag"])
        self.assertEqual(compare(p, y, x)["finding"], "DISADVANTAGE")
        x["candidate"] = deepcopy(x["esn"])
        self.assertEqual(compare(p, y, x)["finding"], "EQUIVALENT")
        p["min_blocks"] = 4
        self.assertEqual(compare(p, y, x)["finding"], "INSUFFICIENT")

    def test_mismatched_window_and_wrong_source(self):
        p, y, x = series()
        with self.assertRaises(ValueError):
            comparison.compare(p, y, x, expect_plan=digest(p), expect_actuals="0"*64)
        x["lag"]["s1"].pop(p["timestamps"][0])
        with self.assertRaises(ValueError):
            compare(p, y, x)
