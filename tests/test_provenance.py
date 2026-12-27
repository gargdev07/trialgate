import contextlib
import io
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from trialgate.core import assess, lock, replay, sign_test
from trialgate.__main__ import main, render

EX = Path(__file__).resolve().parents[1] / "examples"


def sha(s):
    return hashlib.sha256(s.encode()).hexdigest()


def example(name):
    policy = lock(json.loads((EX / (name + ".json")).read_text()))
    data = (EX / (name + ".csv")).read_text()
    manifest = dict(study="forecast", code="abc123", runtime="cpu", dataset="v1",
                    policy_sha256=policy["sha256"], scores_sha256=sha(data),
                    units={"forecast": {u: sha("case-" + u) for u in
                           policy["protocol"]["tasks"]["forecast"]["units"]}},
                    reason="Synthetic provenance demonstration")
    return policy, data, manifest


class Provenance(unittest.TestCase):
    def setUp(self):
        a,s,m = example("original")
        self.original = assess(a, s, manifest=m)
        alternative = lock(json.loads((EX / "alternative.json").read_text()))
        amended = dict(m, policy_sha256=alternative["sha256"])
        self.parent = assess(alternative, s, "explore", self.original, amended)
        self.p,self.s,self.m = example("fresh")

    def confirm(self):
        return assess(self.p,self.s,"confirm",self.parent,self.m)

    def test_direct_confirmation_rejects_relaxed_threshold(self):
        with self.assertRaisesRegex(ValueError, "retain parent rules"):
            assess(self.p, self.s, "confirm", self.original, self.m)

    def test_renamed_case(self):
        self.m["units"]["forecast"]["15"] = sha("case-4")
        self.assertEqual(self.confirm()["decision"]["status"],"UNKNOWN")

    def test_no_downgrade(self):
        with self.assertRaises(ValueError):
            assess(self.p,self.s,"confirm",self.parent)

    def test_wrong_binding(self):
        for k in ("scores_sha256","policy_sha256","study"):
            with self.subTest(k=k), self.assertRaises(ValueError):
                assess(self.p,self.s,"confirm",self.parent,dict(self.m,**{k:"wrong"}))

    def test_duplicate_content(self):
        self.m["units"]["forecast"]["12"] = sha("case-11")
        with self.assertRaises(ValueError):
            self.confirm()

    def test_valid_replay(self):
        b = self.confirm()
        self.assertTrue(replay(b,b["sha256"])["decision"]["eligible"])
        self.assertIn("Synthetic provenance",render(b))

    def test_no_html_injection(self):
        self.m["reason"] = "<img src=x>"
        self.assertNotIn("<img", render(self.confirm()))

    def test_exact_sign(self):
        self.assertEqual(sign_test(18,2),"211/524288")
        self.assertIsNone(sign_test(0,0))
        self.assertEqual(sign_test(5,5),"1")

    def test_committed_manifest(self):
        p, _, _ = example("original")
        m = json.loads((EX / "manifest.json").read_text())
        b = assess(p, (EX / "original.csv").read_bytes().decode(), manifest=m)
        self.assertEqual(b["decision"]["status"], "FAILED")

    def test_strict(self):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.check_strict()

    def check_strict(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            for name,val in (("lock",self.p),("manifest",self.m),("parent",self.parent)):
                (base/name).write_text(json.dumps(val))
            (base/"scores").write_bytes(self.s.encode())
            args = ["confirm",str(base/"parent"),str(base/"lock"),str(base/"scores"),
                    "-o",str(base/"out"),"--strict","--manifest",str(base/"manifest"),
                    "--expect-policy",self.p["sha256"]]
            self.assertEqual(main(args),3)
            self.assertEqual(main(args+["--expect-parent","bad"]),3)
            self.assertEqual(main(args+["--expect-parent",self.parent["sha256"]]),0)
            replay_args = ["replay",str(base/"out/bundle.json"),"--strict"]
            self.assertEqual(main(replay_args),3)
            self.assertEqual(main(replay_args+["--expect",self.confirm()["sha256"]]),0)
