"""Acceptance assertions against live MLflow, independent of provisioning."""
import os
import time
from pathlib import Path

import requests
from mlflow import MlflowClient
from mlflow.exceptions import MlflowException

from trialgate import sdk
from trialgate.integrations import log_mlflow_verified

ENDPOINT = "https://127.0.0.1:5050"
PIN = "98be138a3a84c917ecc49ec1c20edb43801d8defc6edb0727789e665f78ce668"


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def decision(gate):
    predictions = Path("examples/predictions.csv").read_text()
    if gate == "FAIL":
        predictions = predictions.replace("10,12,11", "10,12,999")
    result = sdk.paired(Path("examples/mae.json").read_text(),
                        targets=Path("examples/targets.csv").read_text(),
                        predictions=predictions, expect_policy=PIN)
    require(result.gate == gate, "Decision drift")
    return result


def probe(cluster):
    def rest(path, user="writer", body=None, expected=200, url=ENDPOINT):
        response = requests.request(
            "GET" if body is None else "POST", url + "/api/2.0/mlflow/" + path,
            auth=(user, cluster.passwords[user]) if user else None, json=body,
            verify=str(cluster.ca), timeout=30, allow_redirects=False)
        require(response.status_code == expected,
                f"{path.split('?')[0]} expected {expected}, got {response.status_code}")
        if expected == 200:
            return response.json()

    def check(run, expected, url=ENDPOINT, status="FINISHED"):
        path = "runs/get?run_id=" + run
        rest(path, None, expected=401, url=url)
        rest(path, "outsider", expected=403, url=url)
        rest("runs/set-tag", "outsider", dict(run_id=run, key="trialgate.paired.gate",
                                               value="invalid"), expected=403, url=url)
        record = rest(path, url=url)["run"]
        tags = [(item["key"], item["value"]) for item in record["data"]["tags"]
                if item["key"].startswith("trialgate.")]
        info = record["info"]
        require(info["run_id"] == run and info["status"] == status
                and sorted(tags) == sorted(expected.items()), "REST record mismatch")

    def publish(result):
        run = client.create_run(experiment).info.run_id
        log_mlflow_verified(result, client=client, run_id=run)
        client.set_terminated(run)
        expected = {"trialgate.paired." + k: v for k, v in result.summary().items()}
        require(len(expected) == 4, "Unexpected summary size")
        check(run, expected)
        return run, expected

    def require_unavailable(run):
        try:
            log_mlflow_verified(positive, client=client, run_id=run)
        except (MlflowException, requests.ConnectionError, requests.Timeout) as exc:
            if isinstance(exc, MlflowException):
                require(any(term in str(exc) for term in ("Connection", "Max retries", "EOF", "timed out")),
                        "Unexpected client failure")
            return
        raise RuntimeError("Unavailable record accepted")

    def reject_partial():
        try:
            log_mlflow_verified(positive, client=client, run_id=partial)
        except sdk.GateError as exc:
            require("incomplete audit tags" in str(exc), "Unexpected rejection")
        else:
            raise RuntimeError("Incomplete record accepted")
        check(partial, first, status="RUNNING")

    positive, negative = decision("PASS"), decision("FAIL")
    os.environ.update(MLFLOW_TRACKING_USERNAME="writer",
                      MLFLOW_TRACKING_PASSWORD=cluster.passwords["writer"],
                      MLFLOW_TRACKING_SERVER_CERT_PATH=str(cluster.ca))
    for user in ("writer", "outsider"):
        rest("users/create", "admin", dict(username=user, password=cluster.passwords[user]))
    client = MlflowClient(tracking_uri=ENDPOINT)
    experiment = client.create_experiment("resilience")
    original = publish(positive)
    check(*original, url=cluster.direct("b"))
    cluster.route("a")
    print("PASS persisted on A and read through B. Access controls verified.", flush=True)
    partial = client.create_run(experiment).info.run_id
    first = {}
    interrupted = []

    class Interrupt:
        get_run = staticmethod(client.get_run)

        def set_tag(self, run, key, value):
            client.set_tag(run, key, value)
            first[key] = value
            interrupted.append(time.monotonic())
            cluster.kill("a")
            raise ConnectionAbortedError("Test stopped writer after first acknowledged tag")

    try:
        log_mlflow_verified(positive, client=Interrupt(), run_id=partial)
    except ConnectionAbortedError:
        require(len(first) == 1 and first.items() <= original[1].items(), "Wrong partial tags")
    else:
        raise RuntimeError("Interrupted write succeeded")
    cluster.route("b")
    check(*original)
    print(f"A loss through authorized B read and denial checks: {time.monotonic()-interrupted[0]:.3f}s")
    reject_partial()
    replacement = publish(negative)
    require(len({original[0], partial, replacement[0]}) == 3, "Run ID reuse")
    cluster.kill("b")
    require_unavailable(original[0])
    print("Partial record rejected, FAIL persisted on B, complete outage surfaced.", flush=True)
    start = time.monotonic()
    cluster.boot("c")
    cluster.route("c")
    for result, record in ((positive, original), (negative, replacement)):
        check(*record)
        log_mlflow_verified(result, client=client, run_id=record[0])
        check(*record)
    reject_partial()
    print(f"Fresh C launch through recovery checks: {time.monotonic()-start:.3f}s")
