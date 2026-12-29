"""Disposable PostgreSQL and HAProxy faults on a GitHub-hosted runner."""
import os
import signal
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from pathlib import Path

import psycopg2
import requests
from mlflow import MlflowClient

from cluster_probe import decision, require
from mlflow_cluster import PG, ready, secret
from trialgate import sdk
from trialgate.integrations import log_mlflow_verified


def exercise(root, stack):
    def run(*args):
        subprocess.run(args, cwd=root, check=True, timeout=60)

    def launch(*args, **options):
        process = subprocess.Popen(args, cwd=root, start_new_session=True, **options)

        def cleanup():
            if process.poll() is None:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait(timeout=10)

        stack.callback(cleanup)
        return process

    def sql(port, database="tracking"):
        db = psycopg2.connect(host=str(root), port=port, dbname=database, user="postgres")
        stack.callback(db.close)
        db.autocommit = True
        return db.cursor()

    def start(name, port):
        run(PG+"pg_ctl", "-D", name, "-l", name+".log", "-o",
            f"-k {root} -h 127.0.0.1 -p {port}", "start")

        def stop():
            if (root/name/"postmaster.pid").exists():
                run(PG+"pg_ctl", "-D", name, "-m", "immediate", "stop")

        stack.callback(stop)
        return stop

    key, admin, writer = secret(), secret(), secret()
    (root/"pw").write_text(secret()+"\n")
    run(PG+"initdb", "-D", "leader", "-U", "postgres", "--auth-local=trust",
        "--auth-host=scram-sha-256", "--pwfile=pw")
    fence = start("leader", 55432)
    setup = sql(55432, "postgres")
    setup.execute("CREATE ROLE tracker LOGIN PASSWORD %s", (key,))
    setup.execute("CREATE DATABASE tracking OWNER tracker")
    setup.execute("CREATE DATABASE auth OWNER tracker")
    run(PG+"pg_basebackup", "-D", "replica", "-h", str(root), "-p", "55432",
        "-U", "postgres", "-R", "-X", "stream", "-c", "fast")
    start("replica", 55433)
    setup.execute("ALTER SYSTEM SET synchronous_standby_names = '*'")
    setup.execute("ALTER SYSTEM SET synchronous_commit = 'remote_apply'")
    setup.execute("SELECT pg_reload_conf()")

    def synced():
        setup.execute("SELECT count(*) FROM pg_stat_replication "
                      "WHERE state='streaming' AND sync_state='sync'")
        return setup.fetchone() == (1,)

    ready(synced, 30)
    primary = sql(55432)
    replica = sql(55433)
    primary.execute("SHOW synchronous_commit")
    require(primary.fetchone() == ("remote_apply",), "Unexpected commit mode")
    replica.execute("SELECT pg_is_in_recovery()")
    require(replica.fetchone() == (True,), "Standby required")
    print("Synchronous streaming with remote_apply", flush=True)
    ca = str(root/"cert")
    run("openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
        "-subj", "/CN=localhost", "-addext", "subjectAltName=IP:127.0.0.1",
        "-keyout", "key", "-out", ca)
    uri = "postgresql+psycopg2://tracker@/"
    (root/"auth.ini").write_text("[mlflow]\ndefault_permission = NO_PERMISSIONS\n"
                                 f"database_uri = {uri}auth\nadmin_username = admin\n")
    env = dict(os.environ, PGHOST="127.0.0.1,127.0.0.1", PGPORT="55432,55433",
               PGTARGETSESSIONATTRS="read-write", PGPASSWORD=key, PGCONNECT_TIMEOUT="3",
               MLFLOW_FLASK_SERVER_SECRET_KEY=secret(), MLFLOW_AUTH_ADMIN_PASSWORD=admin,
               MLFLOW_AUTH_CONFIG_PATH=str(root/"auth.ini"),
               MLFLOW_SERVER_ALLOWED_HOSTS="127.0.0.1:*")
    launch("mlflow", "server", "--app-name", "basic-auth", "--workers", "1",
           "--host", "127.0.0.1", "--port", "15053", "--backend-store-uri", uri+"tracking",
           "--no-serve-artifacts", "--gunicorn-opts", f"--certfile={ca} --keyfile={root}/key",
           env=env)
    endpoints = ["https://127.0.0.1:15051", "https://127.0.0.1:15052"]
    proxies = []
    for port in (15051, 15052):
        path = root/f"{port}.cfg"
        path.write_text(f"""defaults
    mode tcp
    timeout connect 3s
    timeout client 30s
    timeout server 30s
listen tracking
    bind 127.0.0.1:{port}
    server tracking 127.0.0.1:15053
""")
        proxies.append(launch("haproxy", "-db", "-f", path))

    def online(url):
        try:
            return requests.get(url+"/health", verify=ca, timeout=4).status_code == 200
        except requests.exceptions.SSLError as exc:
            if "CERTIFICATE_VERIFY_FAILED" in str(exc):
                raise
            return False

    for url in endpoints:
        ready(lambda: online(url), 120)
    api = "/api/2.0/mlflow/"
    requests.post(endpoints[0]+api+"users/create", json=dict(username="writer", password=writer),
                  auth=("admin", admin), verify=ca, timeout=10).raise_for_status()
    os.environ.update(MLFLOW_TRACKING_USERNAME="writer", MLFLOW_TRACKING_PASSWORD=writer,
                      MLFLOW_TRACKING_SERVER_CERT_PATH=ca)
    first, second = [MlflowClient(tracking_uri=u) for u in endpoints]
    experiment = first.create_experiment("recovery")
    positive, negative = decision("PASS"), decision("FAIL")

    def verified(client, result):
        run_id = client.create_run(experiment).info.run_id
        log_mlflow_verified(result, client=client, run_id=run_id)
        client.set_terminated(run_id)
        return run_id

    def check(cursor, run_id, result):
        expected = {"trialgate.paired."+k: v for k, v in result.summary().items()}
        cursor.execute("SELECT key,value FROM tags WHERE run_uuid=%s AND key LIKE 'trialgate.%%'",
                       (run_id,))
        require(dict(cursor.fetchall()) == expected, "PostgreSQL tag mismatch")
        url = endpoints[1]+api+"runs/get?run_id="+run_id
        require(requests.get(url, verify=ca, timeout=10).status_code == 401, "Anonymous read")
        response = requests.get(url, auth=("writer", writer), verify=ca, timeout=10)
        response.raise_for_status()
        item = response.json()["run"]
        tags = {v["key"]: v["value"] for v in item["data"]["tags"]
                if v["key"].startswith("trialgate.")}
        require(tags == expected and item["info"]["run_id"] == run_id
                and item["info"]["status"] == "FINISHED", "HTTP mismatch")

    passed = verified(first, positive)
    check(replica, passed, positive)
    partial = first.create_run(experiment).info.run_id
    primary.execute("SELECT pg_advisory_lock(34211)")
    primary.execute("""CREATE FUNCTION hold_tag() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          IF NEW.key LIKE 'trialgate.%' THEN
            PERFORM pg_advisory_xact_lock(34211);
          END IF;
          RETURN NEW;
        END $$""")
    primary.execute("CREATE TRIGGER pause BEFORE INSERT ON tags FOR EACH ROW EXECUTE FUNCTION hold_tag()")

    def waiting():
        primary.execute("SELECT count(*) FROM pg_locks WHERE locktype='advisory' "
                        "AND objid=34211 AND NOT granted")
        return primary.fetchone() == (1,)

    with ThreadPoolExecutor(1) as pool:
        pending = pool.submit(log_mlflow_verified, positive, client=first, run_id=partial)
        try:
            ready(waiting, 10)
            proxies[0].kill()
            require(proxies[0].wait(timeout=5) == -9, "First proxy survived")
        finally:
            primary.execute("SELECT pg_advisory_unlock(34211)")
        error = pending.exception(timeout=20)
        require(error is not None and any(x in str(error) for x in ("Connection", "EOF", "Max retries")),
                "Expected interrupted transport")
    check(replica, passed, positive)
    try:
        log_mlflow_verified(positive, client=second, run_id=partial)
    except sdk.GateError as exc:
        require("incomplete" in str(exc), "Unexpected partial result")
    else:
        raise RuntimeError("Incomplete write accepted")
    primary.execute("SELECT count(*) FROM tags WHERE run_uuid=%s AND key LIKE 'trialgate.%%'", (partial,))
    require(primary.fetchone() == (1,), "Expected a single committed tag")
    failed = verified(second, negative)
    check(replica, failed, negative)
    print("Proxy killed during blocked insert, one tag committed, partial retry rejected. "
          "Alternate endpoint verified PASS and FAIL.", flush=True)
    require(synced(), "Lost synchronous standby")
    start_time = time.monotonic()
    fence()
    require(not (root/"leader/postmaster.pid").exists(), "Original server not fenced")
    run(PG+"pg_ctl", "-D", "replica", "-w", "promote")
    promoted = sql(55433)
    promoted.execute("SELECT pg_is_in_recovery(), current_setting('transaction_read_only')")
    require(promoted.fetchone() == (False, "off"), "Promotion failed")
    # Only retry a read. Never replay an ambiguous write.
    def recovered():
        response = requests.get(endpoints[1]+api+"runs/get?run_id="+passed,
                                auth=("writer", writer), verify=ca, timeout=8)
        if response.status_code >= 500:
            print("Read unavailable after promotion", response.status_code, flush=True)
            return False
        response.raise_for_status()
        return True

    ready(recovered, 60)
    check(promoted, passed, positive)
    check(promoted, failed, negative)
    promoted.execute("SELECT count(*) FROM tags WHERE run_uuid=%s AND key LIKE 'trialgate.%%'", (partial,))
    require(promoted.fetchone() == (1,), "Partial record lost")
    fresh = verified(second, positive)
    check(promoted, fresh, positive)
    print(f"Fenced primary through promotion, readback and fresh write: {time.monotonic()-start_time:.3f}s")


if __name__ == "__main__":
    require(os.getenv("RUNNER_ENVIRONMENT") == "github-hosted", "Disposable hosted runner required")
    os.umask(0o077)
    with tempfile.TemporaryDirectory() as folder, ExitStack() as stack:
        exercise(Path(folder), stack)
