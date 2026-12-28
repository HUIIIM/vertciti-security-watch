"""Monitor workflow covers gate 3 (OPS-2 follow-up to #44; docs/SLO.md).

#44's monitor probed gate 2 only, so a gate 3 outage never reached the run log,
SLO-2 freshness or the alert issue. These tests pin the gate 3 probe job (read-only,
hash-locked driver, Chrome sandbox kept) and run the record job's append step for
real against a bare git remote: both gates must land in the hash-chained log, a
missing gate 3 record must be logged as ERROR, and a gate 3 FAIL must alert.
"""

import base64
import json
import os
import re
import shutil
import subprocess
import textwrap
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
WF = (ROOT / ".github" / "workflows" / "monitor.yml").read_text(encoding="utf-8")

needs_tools = pytest.mark.skipif(not (shutil.which("git") and shutil.which("bash")),
                                 reason="needs git and bash")


def _job(name: str) -> str:
    """Text of one job block under `jobs:` in monitor.yml."""
    m = re.search(r"^  %s:\n(.*?)(?=^  [A-Za-z0-9_-]+:\n|\Z)" % re.escape(name), WF,
                  re.MULTILINE | re.DOTALL)
    assert m, "job %r missing from monitor.yml" % name
    return m.group(1)


def _step_script(step_id: str) -> str:
    """The `run: |` script of the step with the given id, dedented."""
    lines = WF.splitlines()
    start = next(i for i, ln in enumerate(lines) if ln.strip() == "id: %s" % step_id)
    run = next(i for i in range(start, len(lines)) if lines[i].strip() == "run: |")
    indent = len(lines[run]) - len(lines[run].lstrip()) + 2
    body = []
    for ln in lines[run + 1:]:
        if ln.strip() and len(ln) - len(ln.lstrip()) < indent:
            break
        body.append(ln)
    return textwrap.dedent("\n".join(body)) + "\n"


def test_gate3_probe_job_is_read_only_and_hash_locked() -> None:
    job = _job("probe-gate3")
    assert "persist-credentials: false" in job
    assert "permissions:" not in job, "probe must inherit the read-only top-level token"
    assert "--require-hashes -r requirements-gate3.txt" in job
    assert "qa-gates/touch-target-check.sh https://vertciti.com/" in job
    assert "GATE_JSON_OUT:" in job and "GATE_TRACE_ID: monitor-" in job


def test_gate3_probe_keeps_the_chromium_sandbox() -> None:
    job = _job("probe-gate3")
    assert "apparmor_restrict_unprivileged_userns" in job
    assert "TOUCH_TARGET_NO_SANDBOX" not in job


def test_record_job_waits_for_both_probes_and_checks_both_slos() -> None:
    rec = _job("record")
    assert re.search(r"needs:\s*\[probe, probe-gate3\]", rec), rec
    assert "needs.probe-gate3.outputs.record" in rec
    assert '--gates "homepage-200 touch-target"' in rec


def _record(tmp: Path, gate: str, rc: int, script: str) -> str:
    detail = tmp / "detail-in.json"
    detail.write_text("{}", encoding="utf-8")
    out = tmp / ("%s-%d.json" % (gate, rc))
    subprocess.run(["python3", "-I", str(ROOT / "qa-gates" / "run_record.py"), "write",
                    str(out), gate, str(rc), str(ROOT / script), str(detail)], check=True)
    return base64.b64encode(out.read_bytes()).decode()


def _append(tmp: Path, remote: Path, label: str, rec2: str, rec3: str) -> dict:
    wc = tmp / ("wc-" + label)
    subprocess.run(["git", "clone", "-q", str(remote), str(wc)], check=True,
                   capture_output=True)
    shutil.copytree(ROOT / "qa-gates", wc / "qa-gates")
    shutil.copytree(ROOT / "scripts", wc / "scripts")
    rt = tmp / ("rt-" + label)
    rt.mkdir()
    out = tmp / ("out-" + label)
    out.write_text("", encoding="utf-8")
    script = tmp / "append.sh"
    script.write_text(_step_script("log"), encoding="utf-8")
    env = dict(os.environ, RUNNER_TEMP=str(rt), GITHUB_OUTPUT=str(out),
               GATE_TRACE_ID="monitor-test-" + label, RECORD_B64=rec2, RECORD3_B64=rec3,
               GIT_CONFIG_GLOBAL=os.devnull)
    res = subprocess.run(["bash", str(script)], cwd=wc, env=env, capture_output=True,
                         text=True)
    assert res.returncode == 0, res.stdout + res.stderr
    return dict(ln.split("=", 1) for ln in out.read_text(encoding="utf-8").splitlines())


@needs_tools
def test_append_step_logs_both_gates_in_one_chain(tmp_path: Path) -> None:
    remote = tmp_path / "remote.git"
    subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
    p2 = _record(tmp_path, "homepage-200", 0, "qa-gates/homepage-200-check.sh")
    p3 = _record(tmp_path, "touch-target", 0, "qa-gates/touch-target-check.sh")
    f3 = _record(tmp_path, "touch-target", 1, "qa-gates/touch-target-check.sh")

    ok = _append(tmp_path, remote, "pass", p2, p3)
    assert ok == {"summary": "homepage-200=PASS touch-target=PASS", "result": "PASS"}
    missing = _append(tmp_path, remote, "missing", p2, "")
    assert missing["summary"] == "homepage-200=PASS touch-target=ERROR"
    assert missing["result"] == "ALERT"
    failed = _append(tmp_path, remote, "fail", p2, f3)
    assert failed["summary"] == "homepage-200=PASS touch-target=FAIL"
    assert failed["result"] == "ALERT"

    log = tmp_path / "runs.jsonl"
    log.write_bytes(subprocess.run(["git", "-C", str(remote), "show",
                                    "monitor/run-log:runs.jsonl"],
                                   check=True, capture_output=True).stdout)
    rows = [json.loads(ln) for ln in log.read_text(encoding="utf-8").splitlines()]
    assert [(r["gate"], r["result"]) for r in rows] == [
        ("homepage-200", "PASS"), ("touch-target", "PASS"),
        ("homepage-200", "PASS"), ("touch-target", "ERROR"),
        ("homepage-200", "PASS"), ("touch-target", "FAIL")]
    verify = subprocess.run(["python3", "-I", str(ROOT / "scripts" / "run-log.py"),
                             "verify", str(log)], capture_output=True, text=True)
    assert verify.returncode == 0, verify.stdout + verify.stderr
