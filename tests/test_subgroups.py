import json
import unittest
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory

from trialgate import sdk
from trialgate.__main__ import main
from trialgate.core import digest
from trialgate.subgroups import _adjust, audit


def plan():
    return dict(schema="subgroups/v1", key=["id"], target="y", candidate="m", baseline="b",
                metric="mae", sampling=dict(kind="paired"), minimum_rows=2, minimum_units=2,
                draws=200, seed=42, test="none",
                partitions=[dict(columns=["region"], purpose="exploratory")])


RAW = (b"id,y,m,b,region,week,entity\n"
       b"1,1,1,4,A,1,p1\n2,0,0,3,A,2,p1\n3,0,1,0,B,3,p2\n4,1,2,1,B,4,p2\n")


def run(raw=RAW, **kwargs):
    p = dict(plan(), **kwargs)
    return audit(raw, p, expect_plan=digest(p)).report


class Groups(unittest.TestCase):
    def test_reversal_and_repeatability(self):
        r = run()
        self.assertEqual(r["overall"]["advantage"], "1.000000000000")
        self.assertEqual(r["reversals"], 1)
        self.assertEqual(r["groups"][1]["result"], "REGRESSION")
        self.assertTrue(r["groups"][1]["reversal"])
        self.assertFalse(r["eligible"])
        self.assertEqual(r, run())
        self.assertEqual(run(metric="accuracy")["overall"]["result"], "TIE")
        self.assertEqual(run(metric="rmse")["overall"]["candidate"], "0.707106781187")

    def test_clusters_and_blocks(self):
        r = run(sampling=dict(kind="cluster", column="entity"))
        self.assertEqual(r["overall"]["units"], 2)
        self.assertTrue(all(g["result"] == "INSUFFICIENT" for g in r["groups"]))
        self.assertEqual(r["reversals"], 0)
        config = dict(kind="block", column="week", length=2)
        r = run(sampling=config)
        self.assertEqual(r["overall"]["units"], 2)
        self.assertIsNotNone(r["overall"]["interval"])
        self.assertIsNone(r["groups"][0]["interval"])
        with self.assertRaises(sdk.InputError):
            run(RAW.replace(b"B,4", b"B,5"), sampling=config)
        with self.assertRaises(sdk.InputError):
            run(sampling=config, test="holm_sign_flip")

    def test_missing_and_intersections(self):
        r = run(RAW + b"5,1,,0,,5,p2\n",
                partitions=[dict(columns=["region", "entity"], purpose="declared")])
        self.assertEqual(r["missing"], {"m": 1})
        self.assertEqual(r["overall"]["submitted"], 5)
        self.assertEqual(r["overall"]["complete"], 4)
        self.assertIsNone(r["groups"][0]["group"]["region"])
        self.assertEqual(r["groups"][0]["result"], "INSUFFICIENT")

    def test_holm_family(self):
        a, b, c = (dict(p="raw") for _ in range(3))
        _adjust([(Fraction(1, 4), a), (Fraction(1, 10), b), (Fraction(1, 3), c)])
        self.assertEqual([r["holm_p"] for r in (a, b, c)], ["1/2", "3/10", "1/2"])
        r = run(test="holm_sign_flip", partitions=[
            dict(columns=["region"], purpose="declared"),
            dict(columns=["week"], purpose="exploratory")])
        self.assertEqual(r["family_size"], 2)
        self.assertGreaterEqual(Fraction(r["groups"][1]["holm_p"]), Fraction(r["groups"][1]["p"]))
        self.assertNotIn("p", r["groups"][-1])

    def test_invalid_inputs(self):
        for value in (RAW + RAW.splitlines()[1], RAW.replace(b"id,y", b"y,y"),
                      RAW.replace(b"1,1,4", b"1,,NaN")):
            with self.assertRaises(sdk.InputError):
                run(value)
        with self.assertRaises(sdk.InputError):
            run(partitions=plan()["partitions"]*2)
        with self.assertRaises(sdk.InputError):
            audit(RAW, plan(), expect_plan="invalid")

    def test_cli(self):
        with TemporaryDirectory() as folder:
            config, data, out = (Path(folder)/name for name in ("plan", "data", "report"))
            config.write_text(json.dumps(plan()))
            data.write_bytes(RAW)
            self.assertEqual(main(["subgroups", str(config), str(data),
                                   "--expect-plan", digest(plan()), "-o", str(out)]), 2)
            self.assertEqual(json.loads(out.read_text()), run())
