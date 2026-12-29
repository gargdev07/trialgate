"""Summarize a completed segmented run via authenticated GitHub CLI reads."""
import json
import math
import re
import subprocess
import sys
from datetime import datetime


def summarize(run, output, revision):
    if (run["headSha"] != revision or run["conclusion"] != "success" or run["attempt"] != 1
            or len(run["jobs"]) != 12):
        raise ValueError("Require a successful first attempt on the approved commit with 12 jobs")
    records = {}
    for line in output.splitlines():
        if '{"workers":' not in line:
            continue
        match = re.match(r"^segment \((\d+)\)\s+", line)
        if not match or match[0].strip() in records:
            raise ValueError("Missing or duplicate segment label")
        records[match[0].strip()] = json.loads(line[line.index('{"workers":'):])
    if set(records) != {f"segment ({i})" for i in range(1, 13)}:
        raise ValueError("Missing timed results")
    previous = None
    results = []
    for job in sorted(run["jobs"], key=lambda j: j["startedAt"]):
        if job["conclusion"] != "success":
            raise ValueError("Failed segment")
        record = records.pop(job["name"])
        workers = record["workers"]
        if len(workers) != 2 or len({w["pid"] for w in workers}) != 2:
            raise ValueError("Expected two workers")
        for w in workers:
            if (not all(math.isfinite(value) for value in w.values())
                    or w["stop"]-w["start"] < 14400 or w["cycles"] < 1
                    or not 0 <= w["peak_growth_kib"] <= 32768):
                raise ValueError("Invalid measurement")
        overlap = min(w["stop"] for w in workers) - max(w["start"] for w in workers)
        if overlap < .95*14400 or not math.isclose(overlap, record["overlap"]):
            raise ValueError("Insufficient or inconsistent overlap")
        begin, end = [datetime.fromisoformat(job[k].replace("Z", "+00:00"))
                      for k in ("startedAt", "completedAt")]
        if (end-begin).total_seconds() < 14400 or (previous and begin < previous):
            raise ValueError("Invalid job timeline")
        results.append(dict(segment=job["name"], started=job["startedAt"], ended=job["completedAt"],
                            job_gap_s=(begin-previous).total_seconds() if previous else None,
                            overlap=overlap, cycles=sum(w["cycles"] for w in workers),
                            workers=workers))
        previous = end
    return dict(sha=revision, outcomes=3*sum(r["cycles"] for r in results), segments=results)


if __name__ == "__main__":
    job_id, revision = sys.argv[1:]
    if not job_id.isdecimal() or not re.fullmatch("[0-9a-f]{40}", revision):
        raise SystemExit("Supply run number and approved commit")
    def read(*options):
        return subprocess.check_output(["gh", "run", "view", job_id, "--repo",
                                        "gargdev07/trialgate", *options], encoding="utf8")
    metadata = json.loads(read("--json", "headSha,conclusion,attempt,jobs"))
    print(json.dumps(summarize(metadata, read("--log"), revision), indent=2))
