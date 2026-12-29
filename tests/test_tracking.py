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
