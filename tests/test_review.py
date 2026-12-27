import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from fractions import Fraction
from trialgate.core import assess, lock, parse, replay, summarize
from trialgate.__main__ import main, render

EX = Path(__file__).resolve().parents[1] / "examples"


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.p, self.alt, self.fresh = [parse((EX / (s+".json")).read_text())
                                        for s in ("original", "alternative", "fresh")]
        self.s, self.new = [(EX / (s+".csv")).read_text() for s in ("original","fresh")]
        self.a = assess(lock(self.p), self.s)

    def test_conflict(self):
        d = self.a["decision"]
        self.assertEqual(d["status"], "FAILED")
        t = d["tasks"][0]
        self.assertEqual(t["wins"],9)
        self.assertEqual(t["above_ceiling"],[])
        failed = [(c["rule"],Fraction(c["slack"])) for c in t["checks"] if c["status"]=="FAILED"]
        self.assertEqual(failed,[("max",Fraction("-0.000605"))])

    def test_exact_limit(self):
        self.assertTrue(assess(lock(self.p),self.s.replace("0.800605","0.8"))["decision"]["eligible"])

    def test_chain(self):
        e = assess(lock(self.alt),self.s,"explore",self.a)
        self.assertEqual(e["decision"]["status"],"VERIFIED")
        self.assertFalse(e["decision"]["eligible"])
        self.assertEqual(assess(lock(self.alt),self.s,"confirm",e)["decision"]["status"],"UNKNOWN")
        f = assess(lock(self.fresh),self.new,"confirm",e)
        self.assertTrue(replay(f)["decision"]["eligible"])
        self.assertEqual(f["parent"]["parent"]["decision"]["status"],"FAILED")
        self.assertFalse(assess(lock(self.alt),self.s,"confirm",f)["decision"]["eligible"])

    def test_policy_edit(self):
        l = lock(self.p)
        l["protocol"]["name"]="changed"
        with self.assertRaises(ValueError):
            assess(l,self.s)

    def test_invalid_protocols(self):
        for value in [True,-1,11,"2"]:
            self.p["tasks"]["forecast"]["rules"]["min_wins"]=value
            with self.assertRaises(ValueError):
                lock(self.p)
        with self.assertRaises(ValueError):
            parse('{"a":1,"a":2}')

    def test_replay_tampering(self):
        with self.assertRaises(ValueError):
            replay(self.a,"wrong")
        self.a["decision"]["status"]="VERIFIED"
        with self.assertRaises(ValueError):
            replay(self.a)

    def test_invalid_evidence(self):
        rows = self.s.splitlines()
        for s in ["\n".join(rows[:-1]),self.s+rows[1]+"\n",self.s.replace("0.800605","NaN"),
                  self.s.replace("trial","other"),self.s.replace("0.800605","-1")]:
            with self.subTest(s=s):
                self.assertEqual(assess(lock(self.p),s)["decision"]["status"],"UNKNOWN")

    def test_escape(self):
        self.assertNotIn("<script>",render(assess(lock(self.p),self.s.replace("trial","<script>"))))

    def test_order(self):
        rows = self.s.splitlines()
        b = assess(lock(self.p),"\n".join([rows[0]]+rows[:0:-1]))
        self.assertEqual(b["decision"],self.a["decision"])

    def test_tail(self):
        self.assertEqual(summarize(list(map(Fraction,range(1,21))))["p90"],18)
        d=assess(lock(self.p),self.s.replace("0.800605","2.0"))["decision"]
        self.assertEqual(d["tasks"][0]["above_ceiling"],["10"])

    def test_multiple_tasks(self):
        self.p["tasks"]["second"]=self.p["tasks"]["forecast"]
        s=self.s+self.s.split("\n",1)[1].replace("forecast","second")
        self.assertEqual(len(assess(lock(self.p),s)["decision"]["tasks"]),2)

    def test_explore_cannot_swap_data(self):
        with self.assertRaises(ValueError):
            assess(lock(self.alt),self.new,"explore",self.a)

    def test_cli(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            l=tmp+"/p.json"
            self.assertEqual(main(["lock",str(EX/"original.json"),"-o",l]),0)
            args=["verify",l,str(EX/"original.csv"),"-o",tmp+"/run"]
            self.assertEqual(main(args),1)
            self.assertEqual(main(args),3)
            self.assertEqual(main(["replay",tmp+"/run/bundle.json"]),1)
            self.assertTrue(Path(tmp+"/run/report.html").exists())
