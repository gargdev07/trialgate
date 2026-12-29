"""Disposable Linux-only CI fixture. Never point this at an existing database."""
import base64
import os
import re
import secrets
import socket
import ssl
import subprocess
import sys
import time
from contextlib import ExitStack
from pathlib import Path

import psycopg2
import requests

from cluster_probe import probe, require

PG = "/usr/lib/postgresql/16/bin/"
PORTS = {"a": 15051, "b": 15052, "c": 15053}


def secret():
    value = secrets.token_hex(32)
    print("::add-mask::" + value, flush=True)
    return value


def ready(test, seconds):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        try:
            if test():
                return
        except (ssl.SSLCertVerificationError, requests.exceptions.SSLError):
            raise
        except (OSError, requests.ConnectionError, requests.Timeout):
            pass
        time.sleep(1)
    raise TimeoutError("Readiness deadline exceeded")


class Cluster:
    def __init__(self, root, stack):
        self.root = root
        self.stack = stack
        self.ca = root / "ca.pem"
        self.passwords = {user: secret() for user in ("writer", "outsider", "admin")}
        self.database = secret()
        self.flask = secret()
        self.guests = {}
        self.ids = set()
        self.certs = {}

    def run(self, *args):
        subprocess.run(args, cwd=self.root, check=True)

    def start(self, *args):
        process = subprocess.Popen(args, cwd=self.root)

        def cleanup():
            if process.poll() is None:
                process.kill()
                process.wait(timeout=15)

        self.stack.callback(cleanup)
        return process

    def setup(self):
        (self.root / "pw").write_text(secret() + "\n")
        self.run(PG + "initdb", "-D", "db", "-U", "postgres", "--auth-local=trust",
                 "--auth-host=scram-sha-256", "--pwfile=pw")
        self.run(PG + "pg_ctl", "-D", "db", "-l", "pg.log", "-o",
                 f"-k {self.root} -p 55432 -h 127.0.0.1", "start")
        self.stack.callback(self.run, PG + "pg_ctl", "-D", "db", "-m", "fast", "stop")
        db = psycopg2.connect(host=str(self.root), port=55432, user="postgres")
        db.autocommit = True
        with db.cursor() as cursor:
            cursor.execute("CREATE ROLE tracker LOGIN PASSWORD %s", (self.database,))
            for name in ("auth", "tracking"):
                cursor.execute(f"CREATE DATABASE {name} OWNER tracker")
        db.close()
        self.run("openssl", "req", "-x509", "-nodes", "-newkey", "rsa:3072", "-days", "1",
                 "-subj", "/CN=local-ci", "-keyout", "ca.key", "-out", "ca.pem")
        (self.root / "tls").write_text("subjectAltName=IP:127.0.0.1\nextendedKeyUsage=serverAuth\n")
        config = """defaults
    mode tcp
    timeout connect 12s
    timeout check 15s
    timeout client 45s
    timeout server 45s
listen tracking
    bind 127.0.0.1:5050
    option httpchk
    http-check send meth GET uri /health ver HTTP/1.1 hdr Host 127.0.0.1:5050
    http-check expect status 200,401
"""
        for node, port in PORTS.items():
            config += (f"    server {node} 127.0.0.1:{port} check check-ssl verify required "
                       f"ca-file {self.ca} inter 5s fall 2 rise 2"
                       + (" backup" if node != "a" else "") + "\n")
        (self.root / "proxy.cfg").write_text(config)
        self.proxy = self.start("haproxy", "-db", "-f", "proxy.cfg")

    def seed(self, node):
        folder = self.root / node
        folder.mkdir()
        self.run("openssl", "req", "-nodes", "-newkey", "rsa:2048", "-subj", "/CN=" + node,
                 "-keyout", folder / "key", "-out", "node.csr")
        self.run("openssl", "x509", "-req", "-in", "node.csr", "-CA", "ca.pem", "-CAkey",
                 "ca.key", "-CAcreateserial", "-days", "1", "-extfile", "tls", "-out", folder / "cert")
        self.certs[node] = ssl.PEM_cert_to_DER_cert((folder / "cert").read_text())
        uri = "postgresql+psycopg2://tracker@10.0.2.2:55432/"
        (folder / "auth.ini").write_text(
            f"[mlflow]\ndefault_permission = NO_PERMISSIONS\ndatabase_uri = {uri}auth\nadmin_username = admin\n")
        (folder / "meta-data").write_text(f"instance-id: guest-{node}\nlocal-hostname: guest-{node}\n")
        (folder / "start").write_text(f"""#!/bin/bash
set -eu
exec >/dev/ttyS1 2>&1
cd /tmp
export PATH={sys.prefix}/bin:$PATH LD_LIBRARY_PATH={sys.prefix}/lib
export PGPASSWORD={self.database}
export MLFLOW_DISABLE_TELEMETRY=true MLFLOW_AUTH_CONFIG_PATH=/seed/auth.ini
export MLFLOW_SERVER_ALLOWED_HOSTS='127.0.0.1:*'
export MLFLOW_AUTH_ADMIN_PASSWORD={self.passwords['admin']}
export MLFLOW_FLASK_SERVER_SECRET_KEY={self.flask}
exec mlflow server --app-name basic-auth --host 0.0.0.0 --port 5050 --workers 1 \
 --backend-store-uri {uri}tracking --no-serve-artifacts \
 --gunicorn-opts "--certfile=/seed/cert --keyfile=/seed/key --threads 4 --timeout 180"
""")
        payload = base64.b64encode(subprocess.check_output(
            ["tar", "-cf", "-", "cert", "key", "auth.ini", "start"], cwd=folder)).decode()
        (folder / "user-data").write_text(f"""#!/bin/bash
set -eu
exec >/dev/ttyS1 2>&1
trap 'echo TG_ERROR line=$LINENO' ERR
echo TG_BOOT_{node} $(cat /proc/sys/kernel/random/boot_id)
mkdir -p /seed
echo {payload} | base64 -d | tar -xf - -C /seed
echo TG_SEED
tar -C / -xf /dev/vdb
echo TG_RUNTIME
systemd-run --unit=tracking /bin/bash /seed/start
echo TG_LAUNCHED
""")
        self.run("genisoimage", "-quiet", "-R", "-volid", "cidata", "-o", node + ".iso", folder)

    def direct(self, node):
        return f"https://127.0.0.1:{PORTS[node]}"

    def route(self, node):
        context = ssl.create_default_context(cafile=str(self.ca))

        def active():
            require(self.proxy.poll() is None, "Router stopped")
            with socket.create_connection(("127.0.0.1", 5050), timeout=5) as sock:
                with context.wrap_socket(sock, server_hostname="127.0.0.1") as stream:
                    return stream.getpeercert(binary_form=True) == self.certs[node]

        ready(active, 60)
        print("Verified endpoint certificate", node, flush=True)

    def serial(self, node):
        return (self.root / (node + ".log")).read_text(errors="replace")

    def boot(self, node):
        self.seed(node)
        disk = node + ".qcow2"
        self.run("qemu-img", "create", "-f", "qcow2", "-F", "qcow2", "-b", "base.img", disk, "9G")
        # Device ACLs can change after the first guest starts. Keep the
        # acceleration mode constant across the failover boundary.
        require(os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted", "Hosted runner required")
        self.run("sudo", "-n", "setfacl", "-m", f"u:{os.getuid()}:rw", "/dev/kvm")
        require(os.access("/dev/kvm", os.R_OK | os.W_OK), "KVM unavailable")
        print("Starting", node, "KVM", flush=True)
        vm = self.start(
            "qemu-system-x86_64", "-m", "3072", "-smp", "2", "-display", "none", "-monitor",
            "none", "-no-reboot", "-serial", "file:" + node + ".console",
            "-serial", "file:" + node + ".log",
            "-accel", "kvm", "-cpu", "host",
            "-drive", f"file={disk},if=virtio,format=qcow2",
            "-drive", "file=runtime.tar,if=virtio,format=raw,readonly=on", "-cdrom", node + ".iso",
            "-netdev", f"user,id=net0,hostfwd=tcp:127.0.0.1:{PORTS[node]}-:5050",
            "-device", "virtio-net-pci,netdev=net0", "-device", "virtio-rng-pci")
        self.guests[node] = vm

        def healthy():
            require(vm.poll() is None, "VM exited early")
            log = self.serial(node)
            failures = ("TG_ERROR", "Worker failed to boot", "Traceback (most recent call last)")
            require(not any(marker in log for marker in failures),
                    "Guest startup failed")
            if "Listening at:" not in log:
                return False
            return requests.get(self.direct(node) + "/health", verify=str(self.ca),
                                timeout=30).status_code in (200, 401)

        ready(healthy, 180)
        match = re.search(rf"TG_BOOT_{node} ([0-9a-f-]{{36}})", self.serial(node))
        require(match and match[1] not in self.ids, "Missing or reused guest boot ID")
        self.ids.add(match[1])
        print("Ready", node, match[1], flush=True)

    def kill(self, node):
        vm = self.guests[node]
        require(vm.poll() is None, "VM died before injection")
        vm.kill()
        require(vm.wait(timeout=10) == -9, "Expected abrupt VM loss")
        print("Powered off", node, flush=True)


def main():
    os.umask(0o077)
    with ExitStack() as stack:
        cluster = Cluster(Path(os.environ["RUNNER_TEMP"]) / "cluster", stack)
        cluster.setup()
        try:
            cluster.boot("a")
            cluster.route("a")
            cluster.boot("b")
            probe(cluster)
        except Exception:
            for node in cluster.guests:
                if (cluster.root / (node + ".log")).exists():
                    for line in cluster.serial(node).splitlines()[-100:]:
                        if re.search(r"^TG_|Error:|not found|failed to boot|Listening at:", line):
                            print(line[:250])
            raise


if __name__ == "__main__":
    main()
