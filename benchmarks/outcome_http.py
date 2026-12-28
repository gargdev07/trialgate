"""Opt-in, read-only checks of two public documents at a fixed revision."""
import json
from datetime import datetime, timezone
from hashlib import sha256
from time import perf_counter
from urllib.request import urlopen

from trialgate import outcomes
from trialgate.core import digest, require
from .outcomes import HEAD, review

EXPECTED = {
    "forecast": "2f72c995499d97d7e35d8ea5f9701abe5ace43ab384f7a66c90f8b8af8fb7337",
    "temporal": "b86fd95adf538df3d8b4750d758c35ad9a8a7180721e1f0867573a2d154a3818",
}


def probe():
    actor = dict(id="release-agent", family="codex", model_version="unrecorded")
    verifier = dict(id="reader", method="https-get", version="1", family=None, model_version=None)
    policy = dict(schema="outcome/v1", items={})
    runs, checks = {}, {}
    for name, fingerprint in EXPECTED.items():
        url = f"https://raw.githubusercontent.com/gargdev07/trialgate/{HEAD}/docs/{name}.md"
        goal = dict(adapter="http", subject=url, expected=dict(status=200, body_sha256=fingerprint))
        policy["items"][name] = dict(claim="Published file matches commit", executor=actor,
                                     graders=[verifier], goal=goal)
        runs[name] = dict(run=HEAD, executor=actor, executed="2026-12-28T18:47:45Z",
                          artifact_sha256=fingerprint)
    for name, item in policy["items"].items():
        url = item["goal"]["subject"]
        start = perf_counter()
        with urlopen(url, timeout=30) as response:
            require(response.url == url, "Unexpected redirect")
            data = dict(status=response.status, body_sha256=sha256(response.read(1000000)).hexdigest())
        check = dict(binding=outcomes.binding(policy, name, runs[name]), grader=verifier,
                     verified=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                     observation=dict(subject=url, data=data),
                     latency_ms=round((perf_counter()-start)*1000))
        checks[name] = dict(reader=check)
    report = review(policy, runs, checks)
    print(json.dumps(report, indent=2))
    require(report["status"] == "CONFIRMED", "Published files differ from the pinned revision")


if __name__ == "__main__":
    probe()
