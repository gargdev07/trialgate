"""Boundaries, alignment and masking for numerical verification."""
import json
import unittest

from trialgate.core import digest
from trialgate.numeric import assess, replay


def fixture():
    artifacts = {k: "1"*64 for k in ("weights", "inputs", "tokenizer")}
    ref = dict(engine="decimal", version="1", device="cpu", hardware="host", driver="native",
               precision="decimal60")
    cand = dict(ref, engine="test", precision="float32")
    checks = [
        dict(name="layer", op="affine", shape=[2, 2], token_axis=0, dtype="float32", reference_dtype="decimal"),
        dict(name="tokens", op="argmax", shape=[2], token_axis=0, dtype="int64", reference_dtype="int64")]
    profile = dict(op="affine", hardware="host", dtype="float32", atol="0.01", rtol="0.1")
    policy = dict(schema="numeric/v1", artifacts=artifacts, reference=ref, candidate=cand,
                  checks=checks, profiles=[profile])

    def trace(runtime, dtype):
        return dict(schema="trace/v1", runtime=runtime, artifacts=artifacts.copy(), tensors=[
            dict(name="layer", op="affine", shape=[2, 2], dtype=dtype, values=["0", "-1", "2", "3"]),
            dict(name="tokens", op="argmax", shape=[2], dtype="int64", values=[0, 1])])
    return policy, trace(ref.copy(), "decimal"), trace(cand.copy(), "float32")


def audit(*args):
    return assess(*map(json.dumps, args))


class Numeric(unittest.TestCase):
    def setUp(self):
        self.p, self.r, self.c = fixture()
        self.values = self.c["tensors"][0]["values"]

    def report(self):
        return audit(self.p, self.r, self.c)

    def test_exact_boundary_and_asymmetry(self):
        self.values[:2] = ["0.01", "-1.11"]
        self.assertEqual(self.report()["status"], "MATCH")
        self.values[1] = "-1.11000000000001"
        first = self.report()["first_mismatch"]
        self.assertEqual(first["index"], [0, 1])
        self.assertEqual(first["token"], 0)
        self.assertEqual(first["name"], "layer")

    def test_integer_and_zero(self):
        self.c["tensors"][1]["values"][1] = 2
        self.assertEqual(self.report()["first_mismatch"]["token"], 1)
        self.values[0] = "1.01e-2"
        result = self.report()
        self.assertEqual(result["status"], "FAILED")
        self.assertEqual(result["mismatches"], 2)
        self.assertIsNone(result["first_mismatch"]["relative"])
        self.assertEqual(result["first_mismatch"]["name"], "layer")

    def test_nonfinite(self):
        for value in ("NaN", "Infinity", "-Infinity"):
            self.values[0] = self.r["tensors"][0]["values"][0] = value
            self.assertEqual(self.report()["status"], "FAILED")

    def test_missing_profile_and_evidence(self):
        self.p["profiles"].clear()
        self.assertEqual(self.report()["status"], "UNKNOWN")
        self.c["tensors"][1]["values"][0] = 1
        self.assertEqual(self.report()["mismatches"], 1)
        self.assertEqual(self.report()["status"], "UNKNOWN")

    def test_provenance(self):
        for part in self.c["runtime"]:
            _, _, self.c = fixture()
            self.c["runtime"][part] = "other"
            self.assertEqual(self.report()["status"], "UNKNOWN")
        for part in self.c["artifacts"]:
            _, _, self.c = fixture()
            self.c["artifacts"][part] = "0"*64
            self.assertEqual(self.report()["status"], "UNKNOWN")

    def test_alignment(self):
        for key, value in (("shape", [4]), ("dtype", "float16"), ("op", "other")):
            _, _, self.c = fixture()
            self.c["tensors"][0][key] = value
            self.assertEqual(self.report()["status"], "UNKNOWN")
        self.c["tensors"].pop()
        self.assertEqual(self.report()["status"], "UNKNOWN")
        self.c["tensors"].append(self.c["tensors"][0])
        with self.assertRaises(ValueError):
            self.report()

    def test_mask(self):
        self.p["checks"][0].update(op="scores", mask="0011")
        self.p["profiles"][0]["op"] = "scores"
        for trace in (self.r, self.c):
            trace["tensors"][0].update(op="scores", values=["-Infinity", "-Infinity", "1", "2"])
        self.assertEqual(self.report()["status"], "MATCH")
        self.c["tensors"][0]["values"][0] = "-100"
        self.assertEqual(self.report()["status"], "FAILED")
        self.p["checks"][0]["mask"] = "001"
        with self.assertRaises(ValueError):
            self.report()

    def test_pin_and_replay(self):
        args = list(map(json.dumps, (self.p, self.r, self.c)))
        report = assess(*args, expect_policy=digest(self.p))
        self.assertEqual(replay(*args, json.dumps(report)), report)
        with self.assertRaises(ValueError):
            assess(*args, expect_policy="0"*64)
        report["status"] = "FAILED"
        with self.assertRaises(ValueError):
            replay(*args, json.dumps(report))

    def test_malformed(self):
        for value in ("1e9999999", "0x0", True, None, 1.2, "nan"):
            self.values[0] = value
            with self.assertRaises(ValueError):
                self.report()
        self.values[0] = "0"
        self.c["tensors"][1]["values"][0] = 2**63
        with self.assertRaises(ValueError):
            self.report()

    def test_wrong_profile(self):
        for key, value in (("hardware", "gpu"), ("op", "relu"), ("dtype", "float16")):
            self.p, self.r, self.c = fixture()
            self.p["profiles"][0][key] = value
            self.assertIn("layer/missing_profile", self.report()["reasons"])
        self.p["profiles"] *= 2
        with self.assertRaises(ValueError):
            self.report()

    def test_extremes(self):
        self.values[0] = "1e-45"
        self.assertEqual(self.report()["status"], "MATCH")
        for value in ("1e-99", "1e100"):
            self.values[0] = value
            with self.assertRaises(ValueError):
                self.report()

    def test_masked_probability_is_exact(self):
        self.p["checks"][0].update(op="attention", mask="0011")
        self.p["profiles"][0]["op"] = "attention"
        for trace in (self.r, self.c):
            trace["tensors"][0].update(op="attention", values=["0", "0", "0.5", "0.5"])
        self.c["tensors"][0]["values"][0] = "1e-8"
        self.assertEqual(self.report()["first_mismatch"]["issue"], "expected_zero")

    def test_trace_order_and_extra_output(self):
        self.c["tensors"].reverse()
        self.assertEqual(self.report()["status"], "MATCH")
        self.c["tensors"].append(dict(self.c["tensors"][0], name="additional"))
        self.assertEqual(self.report()["status"], "UNKNOWN")

    def test_scalar_and_rank_constraints(self):
        for tensor in (self.p["checks"][0], self.r["tensors"][0], self.c["tensors"][0]):
            tensor["shape"] = []
        del self.p["checks"][0]["token_axis"]
        self.r["tensors"][0]["values"] = ["0"]
        self.c["tensors"][0]["values"] = ["1"]
        self.assertEqual(self.report()["first_mismatch"]["index"], [])
        for shape in ([True], [-1], [0], [1000, 1000]):
            self.p["checks"][0]["shape"] = shape
            with self.assertRaises(ValueError):
                self.report()

    def test_duplicate_policy_key(self):
        with self.assertRaises(ValueError):
            assess('{"schema":"numeric/v1",' + json.dumps(self.p)[1:],
                   json.dumps(self.r), json.dumps(self.c))

    def test_attention_reference(self):
        from trialgate.attention import causal_mask, masked_attention
        mask = causal_mask(6, left_pad=2, window=2)
        self.assertFalse(any(mask[0]))
        self.assertEqual(mask[5], [False, False, False, False, True, True])
        out = masked_attention([[1]]*6, [[10000]]*6, [[i] for i in range(6)], mask)
        self.assertEqual(out["context"][0], [0])
        self.assertEqual(out["context"][2], [2])
        self.assertEqual(out["context"][5], [4.5])
        self.assertEqual(sum(out["attention"][5]), 1)
        self.assertEqual(sum(out["attention"][0]), 0)
        with self.assertRaises(ValueError):
            masked_attention([[1]], [[1]], [[1]], [[1]])
        with self.assertRaises(ValueError):
            masked_attention([[float("inf")]], [[1]], [[1]], [[True]])

    def test_demo_and_replay_cli(self):
        import contextlib
        import io
        import tempfile
        from pathlib import Path
        from examples.numeric_demo import generate
        from trialgate.__main__ import main
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)/"example"
            pin = generate(folder)
            self.assertEqual(pin, "fdf2bb3a8b40292e90d88a1a3b4382ebf6dffc6a6c5435674734c06672cdf2ff")
            common = ["numeric", str(folder/"policy.json"), str(folder/"reference.json")]
            output = str(folder/"report.json")
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                args = common + [str(folder/"faulty.json"), "--expect-policy", pin]
                self.assertEqual(main(args+["-o", output]), 1)
                self.assertEqual(main(args+["-o", output]), 3)
                self.assertEqual(main(args+["--replay", output]), 1)
                self.assertEqual(main(common + [str(folder/"correct.json"), "--replay", output]), 3)
                self.assertEqual(main(common + [str(folder/"correct.json"), "-o", output+".2"]), 0)
            results = json.loads(Path(output).read_text())
            self.assertEqual(results["first_mismatch"]["index"], [2, 0])
            self.assertEqual(results["checks"][1]["mismatches"], 0)
