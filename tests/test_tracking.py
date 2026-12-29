import unittest
from types import SimpleNamespace

from trialgate import sdk
from trialgate.integrations import log_mlflow_verified, tracker_tags


class Tracking(unittest.TestCase):
    def setUp(self):
        self.tags = {"unrelated": "value"}
        self.result = sdk.Result("paired", "VERIFIED", "PASS", "a"*64, "{}")
        self.client = SimpleNamespace(
            get_run=lambda run: SimpleNamespace(info=SimpleNamespace(run_id=run),
                                                 data=SimpleNamespace(tags=self.tags)),
            set_tag=lambda run, key, value: self.tags.update({key: value}))

    def log(self):
        log_mlflow_verified(self.result, client=self.client, run_id="run")

    def test_idempotent(self):
        self.log()
        self.assertEqual(self.tags, {"unrelated": "value", **tracker_tags(self.result)})
        self.client.set_tag = lambda *args: self.fail("duplicate write")
        self.log()
        self.tags["trialgate.paired.gate"] = "FAIL"
        with self.assertRaises(sdk.GateError):
            self.log()

    def test_silent_loss(self):
        self.client.set_tag = lambda *args: None
        with self.assertRaises(sdk.GateError):
            self.log()

    def test_partial_failure(self):
        def partial(run, key, value):
            if key.endswith("gate"):
                raise ConnectionError()
            self.tags[key] = value
        self.client.set_tag = partial
        with self.assertRaises(ConnectionError):
            self.log()
        with self.assertRaises(sdk.GateError):
            self.log()

    def test_lost_response_at_every_write_boundary(self):
        expected = tracker_tags(self.result)
        for acknowledged in range(len(expected) + 1):
            with self.subTest(persisted=acknowledged):
                self.tags.clear()

                def interrupt(run, key, value):
                    if acknowledged:
                        self.tags[key] = value
                    if len(self.tags) == acknowledged:
                        raise TimeoutError("response lost")

                self.client.set_tag = interrupt
                with self.assertRaises(TimeoutError):
                    self.log()
                before = self.tags.copy()
                if not acknowledged:
                    self.client.set_tag = lambda run, key, value: self.tags.update({key: value})
                    self.log()
                    self.assertEqual(self.tags, expected)
                    continue
                self.client.set_tag = lambda *args: self.fail("unexpected retry write")
                if acknowledged == len(expected):
                    self.log()
                else:
                    with self.assertRaisesRegex(sdk.GateError, "incomplete"):
                        self.log()
                self.assertEqual(self.tags, before)

    def test_wrong_run_after_failover(self):
        self.log()
        self.client.get_run = lambda run: SimpleNamespace(
            info=SimpleNamespace(run_id="other"), data=SimpleNamespace(tags=self.tags))
        with self.assertRaisesRegex(sdk.GateError, "run mismatch"):
            self.log()

    def test_readback_outage_after_complete_write(self):
        read = self.client.get_run

        def unavailable(run):
            if len(self.tags) > 1:
                raise ConnectionError("unavailable")
            return read(run)

        self.client.get_run = unavailable
        with self.assertRaises(ConnectionError):
            self.log()
        self.client.get_run = read
        self.client.set_tag = lambda *args: self.fail("duplicate write after recovery")
        self.log()
