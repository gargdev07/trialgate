"""Disposable GitLab acceptance test for a fresh, dedicated CI host only."""
import json
import os
import subprocess
import time
from pathlib import Path
from urllib.request import Request, urlopen


def docker(*args, **kwargs):
    return subprocess.check_output(["docker", *args], text=True, **kwargs).strip()


def wait(probe, attempts=120):
    for _ in range(attempts):
        result = probe()
        if result:
            return result
        time.sleep(5)
    raise TimeoutError(probe.__name__)


def ready():
    state = docker("inspect", "-f", "{{.State.Status}}", "gitlab")
    if state != "running":
        raise RuntimeError("GitLab container " + state)
    # Monitoring endpoints may only allow localhost inside the container.
    return subprocess.call(["docker", "exec", "gitlab", "curl", "--max-time", "5",
                            "-fs", "http://localhost/-/readiness?all=1"],
                           stdout=subprocess.DEVNULL) == 0


def main():
    wait(ready, 80)
    print("GitLab ready", flush=True)
    token = docker("exec", "gitlab", "gitlab-rails", "runner",
                   "u=User.find_by_username('root'); "
                   "t=u.personal_access_tokens.create!(name:'integration', scopes:[:api], "
                   "expires_at:Date.tomorrow); puts t.token").splitlines()[-1]

    def api(path, data=None):
        request = Request("http://127.0.0.1:8181/api/v4/" + path,
                          None if data is None else json.dumps(data).encode(),
                          {"PRIVATE-TOKEN": token, "Content-Type": "application/json"})
        with urlopen(request, timeout=45) as response:
            return json.load(response)

    print("GitLab", api("version")["version"], flush=True)
    project = api("projects", dict(name="audit", initialize_with_readme=True,
                                   default_branch="main", visibility="private"))["id"]
    prefix = f"projects/{project}/"
    runner = api("user/runners", dict(runner_type="project_type", project_id=project,
                                      run_untagged=True))
    docker("run", "-d", "--network", "checks", "--name", "worker", "-e", "REGISTRATION",
           "worker", "sh", "-ec",
           'gitlab-runner register --non-interactive --url http://gitlab --executor shell '
           '--token "$REGISTRATION"; unset REGISTRATION; exec gitlab-runner run',
           env=dict(os.environ, REGISTRATION=runner["token"]))
    files = {f"examples/{name}": Path("examples", name).read_text() for name in
             ["ci.json", "mae.json", "targets.csv", "predictions.csv"]}
    files[".gitlab-ci.yml"] = Path("ci/gitlab.yml").read_text()
    for expected, action in [("success", "create"), ("failed", "update")]:
        if action == "update":
            name = "examples/predictions.csv"
            files = {name: files[name].replace("10,12,11", "10,12,999")}
        commit = api(prefix + "repository/commits", dict(
            branch="main", commit_message=expected, actions=[
                dict(action=action, file_path=k, content=v) for k, v in files.items()]))
        pipeline = wait(lambda: api(prefix + "pipelines?sha=" + commit["id"]))[0]
        url = prefix + "pipelines/" + str(pipeline["id"])
        print("Checking pipeline", pipeline["id"], expected, flush=True)

        def completed():
            status = api(url)["status"]
            if status not in ("success", "failed", "canceled"):
                return False
            for job in api(url + "/jobs"):
                print("Job", job["status"], job.get("failure_reason"))
            return True

        wait(completed, 36)
        report = wait(lambda: api(url + "/test_report")["test_suites"], 15)
        cases = [case for suite in report for case in suite["test_cases"]]
        print([(c["name"], c["status"]) for c in cases])
        if (api(url)["status"] != expected or len(cases) != 1 or
                cases[0]["name"] != "forecast-errors" or cases[0]["status"] != expected):
            raise RuntimeError("Unexpected pipeline or JUnit result")


if __name__ == "__main__":
    main()
