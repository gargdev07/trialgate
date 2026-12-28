"""Networked acceptance client. Only for isolated, ephemeral service tests."""
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests
from mlflow import MlflowClient

from trialgate import sdk
from trialgate.integrations import log_mlflow_verified

URI = "https://tracking.test:5050"
USERS = ("reviewer1", "reviewer2")


def rest(path, user, data=None, status=200):
    auth = None if user is None else (user, os.environ[user])
    response = requests.request("GET" if data is None else "POST",
                                URI + "/api/2.0/mlflow/" + path, auth=auth, json=data,
                                verify="/public/ca.pem", timeout=30)
    if response.status_code != status:
        if "Invalid Host header" in response.text:
            raise RuntimeError("Tracking host not recognized")
        raise RuntimeError(f"{path.split('?')[0]} expected {status}, got {response.status_code}")
    if status == 200:
        return response.json()


def write(user):
    os.environ["MLFLOW_TRACKING_USERNAME"] = user
    os.environ["MLFLOW_TRACKING_PASSWORD"] = os.environ[user]
    client = MlflowClient(tracking_uri=URI)
    experiment = client.create_experiment("acceptance-" + user)
    rows = {}
    for gate in ("PASS", "FAIL"):
        predictions = Path("examples/predictions.csv").read_text()
        if gate == "FAIL":
            predictions = predictions.replace("10,12,11", "10,12,999")
        result = sdk.paired(Path("examples/mae.json").read_text(),
                            targets=Path("examples/targets.csv").read_text(), predictions=predictions,
                            expect_policy="98be138a3a84c917ecc49ec1c20edb43801d8defc6edb0727789e665f78ce668")
        if result.gate != gate:
            raise RuntimeError("Fixture decision drift")
        run = client.create_run(experiment).info.run_id
        for _ in range(2):
            log_mlflow_verified(result, client=client, run_id=run)
        client.set_terminated(run)
        rows[run] = result.summary()
    Path("/state", user).write_text(json.dumps(rows))


def main(phase):
    if phase in USERS:
        return write(phase)
    for _ in range(90):
        try:
            if requests.get(URI + "/health", verify="/public/ca.pem", timeout=3).status_code in (200, 401):
                break
        except requests.exceptions.SSLError:
            raise
        except (requests.ConnectionError, requests.Timeout):
            pass
        time.sleep(2)
    else:
        raise TimeoutError("Tracking server not ready")
    if phase == "write":
        for user in USERS:
            rest("users/create", "admin", dict(username=user, password=os.environ[user]))
        def worker(user):
            env = {key: value for key, value in os.environ.items() if key not in (*USERS, "admin")}
            env[user] = os.environ[user]
            subprocess.run([sys.executable, "-I", __file__, user], env=env, check=True)

        with ThreadPoolExecutor(2) as pool:
            list(pool.map(worker, USERS))
        return
    for user, other in zip(USERS, reversed(USERS)):
        rows = json.loads(Path("/state", user).read_text())
        if len(rows) != 2:
            raise RuntimeError("Missing run")
        for run, expected in rows.items():
            path = "runs/get?run_id=" + run
            rest(path, None, status=401)
            rest(path, other, status=403)
            rest("runs/set-tag", other, dict(run_id=run, key="trialgate.paired.gate",
                                             value="invalid"), status=403)
            record = rest(path, user)["run"]
            tags = {r["key"]: r["value"] for r in record["data"]["tags"]
                    if r["key"].startswith("trialgate.")}
            if (tags != {"trialgate.paired." + k: v for k, v in expected.items()}
                    or record["info"]["status"] != "FINISHED"):
                raise RuntimeError("Persisted tracking metadata mismatch")
            print(user, expected["gate"], "verified after restart, cross-user access denied")


if __name__ == "__main__":
    main(sys.argv[1])
