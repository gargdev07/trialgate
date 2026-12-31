"""Creation and gate-side persistence are independent of report generation."""
import sqlite3
import unittest

from examples.creation_ledger import initialize, record, snapshots
from tests.test_coverage_gate import AS_OF, audit, fixture
from trialgate import sdk


class Inventory(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        initialize(self.db)

    def batch(self, total=1, selected=1, received="2026-01-01T12:03:00Z", failed=False):
        data = fixture(total, selected)
        for key in data["source"]["items"]:
            self.db.execute("INSERT INTO work VALUES(?, '2026-01-01T11:00:00Z')", (key,))
        for key in data["routes"]["items"]:
            self.db.execute("INSERT INTO events VALUES(?, 'route', '2026-01-01T12:00:00Z', NULL)", (key,))
            if failed:
                data["checks"][key]["monitor"]["observation"]["data"]["shipped"] = False
            if received:
                record(self.db, key, data["checks"][key], received)
        data["source"], data["routes"] = snapshots(self.db, AS_OF)
        return data

    def test_selection_bias(self):
        result = audit(self.batch(200, 20))
        self.assertEqual(result.gate, "UNKNOWN")
        self.assertEqual(result.report["rates"], dict(verdict_pass="1", population_verified="1/10"))
        self.assertEqual(len(result.report["gaps"]["missing_record"]), 180)

    def test_report_only(self):
        result = audit(self.batch(received=None))
        self.assertEqual(result.gate, "UNKNOWN")
        self.assertIsNone(result.report["rates"]["verdict_pass"])

    def test_on_time_refutation(self):
        self.assertEqual(audit(self.batch(failed=True)).gate, "FAIL")

    def test_late_refutation_is_not_failure(self):
        data = self.batch(received="2026-01-01T13:00:01Z", failed=True)
        result = audit(data)
        self.assertEqual(result.gate, "UNKNOWN")
        self.assertEqual(result.report["refuted"], [])
        self.assertEqual(result.report["gaps"]["late"], ["job0"])
        earlier, _ = snapshots(self.db, "2026-01-01T13:00:00Z")
        self.assertIsNone(earlier["items"]["job0"]["verdict"])

    def test_snapshot_is_frozen(self):
        data = self.batch(received=None)
        before = audit(data)
        record(self.db, "job0", data["checks"]["job0"], "2026-01-02T00:00:01Z")
        data["source"], data["routes"] = snapshots(self.db, AS_OF)
        self.assertEqual(before.sha256, audit(data).sha256)

    def test_route_and_binding_required(self):
        data = self.batch(received="2026-01-01T13:00:00Z")
        self.assertEqual(audit(data).gate, "PASS")
        key = "job0"
        routes = data["routes"]["items"]
        routes.pop(key)
        self.assertEqual(audit(data).gate, "UNKNOWN")
        routes[key] = "2026-01-01T12:02:00Z"
        self.assertEqual(audit(data).report["gaps"]["invalid_sequence"], [key])
        routes[key] = "2026-01-01T12:00:00Z"
        data["checks"][key]["monitor"]["latency_ms"] += 1
        self.assertEqual(audit(data).report["gaps"]["record_mismatch"], [key])

    def test_rollback_and_duplicate(self):
        self.db.execute("INSERT INTO work VALUES('temp', '2026-01-01T12:00:00Z')")
        self.db.rollback()
        self.assertFalse(snapshots(self.db, AS_OF)[0]["items"])
        data = self.batch()
        with self.assertRaises(sqlite3.IntegrityError):
            record(self.db, "job0", {}, AS_OF)
        data["routes"]["schema"] = "work-routes/v1"
        with self.assertRaises(sdk.InputError):
            audit(data)

    def test_replace_cannot_rewrite_a_late_record(self):
        self.batch(received="2026-01-01T13:00:01Z")
        before = snapshots(self.db, AS_OF)
        for sql in (
            "INSERT OR REPLACE INTO events VALUES('job0','record','2026-01-01T12:01:00Z','bad')",
            "INSERT OR REPLACE INTO work VALUES('job0','2026-01-01T12:00:00Z')",
            "UPDATE work SET id='renamed'",
            "DELETE FROM work",
            "DELETE FROM events",
        ):
            with self.subTest(sql=sql), self.assertRaises(sqlite3.IntegrityError):
                self.db.execute(sql)
        self.assertEqual(before, snapshots(self.db, AS_OF))

    def test_failed_registration_aborts_creation(self):
        self.db.execute("""CREATE TRIGGER lost BEFORE INSERT ON events
                           BEGIN SELECT RAISE(IGNORE); END""")
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("INSERT INTO work VALUES('job','2026-01-01T11:00:00Z')")
        self.assertEqual(self.db.execute("SELECT count(*) FROM work").fetchone(), (0,))

    def test_invalid_digest_and_future_receipt(self):
        data = self.batch()
        verdict = data["source"]["items"]["job0"]["verdict"]
        for change in (dict(checks_sha256="abc"), dict(recorded_at="2026-01-03T00:00:00Z")):
            with self.subTest(change=change), self.assertRaises(sdk.InputError):
                data["source"]["items"]["job0"]["verdict"] = dict(verdict, **change)
                audit(data)
