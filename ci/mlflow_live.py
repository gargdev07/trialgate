"""Check remote writes through a separate HTTP reader after a server restart."""
import json
import sys
from pathlib import Path
from urllib.request import urlopen

from mlflow import MlflowClient
from trialgate import sdk
from trialgate.integrations import log_mlflow

uri = "http://127.0.0.1:5050"
client = MlflowClient(tracking_uri=uri)
state = Path(sys.argv[2])
if sys.argv[1] == "write":
    experiment = client.create_experiment("acceptance")
    expected = {}
    for gate in ("PASS", "FAIL"):
        predictions = Path("examples/predictions.csv").read_text()
        if gate == "FAIL":
            predictions = predictions.replace("10,12,11", "10,12,999")
        result = sdk.paired(Path("examples/mae.json").read_text(),
                            targets=Path("examples/targets.csv").read_text(),
                            predictions=predictions,
                            expect_policy="98be138a3a84c917ecc49ec1c20edb43801d8defc6edb0727789e665f78ce668")
        if result.gate != gate:
            raise RuntimeError(result.summary())
        run = client.create_run(experiment).info.run_id
        log_mlflow(result, client=client, run_id=run)
        client.set_terminated(run)
        expected[run] = {
            "trialgate.paired.kind": "paired",
            "trialgate.paired.status": "VERIFIED" if gate == "PASS" else "FAILED",
            "trialgate.paired.gate": gate,
            "trialgate.paired.sha256": result.sha256,
        }
    state.write_text(json.dumps(expected))
else:
    for run, tags in json.loads(state.read_text()).items():
        with urlopen(uri + "/api/2.0/mlflow/runs/get?run_id=" + run, timeout=10) as response:
            record = json.load(response)["run"]
        found = {t["key"]: t["value"] for t in record["data"]["tags"]
                 if t["key"].startswith("trialgate.")}
        if found != tags or len(found) != 4 or record["info"]["status"] != "FINISHED":
            raise RuntimeError("Tracking mismatch")
        print("REST verified", found["trialgate.paired.gate"])
