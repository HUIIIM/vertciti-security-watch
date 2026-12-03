"""Release workflow and VER-3 ruleset draft (12-05 gate package; docs/GATE-PACK-1205.md).

The release job's build step is run for real against a temporary clone with a
tag: it must refuse a tag that is not vX.Y.Z or that disagrees with GATE_VERSION,
and two builds of the same tag must produce byte-identical archives.
"""

import json
import os
import re
import shutil
import subprocess
import textwrap
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
WF = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
RULESET = ROOT / "docs" / "governance" / "ruleset-main.json"

needs_tools = pytest.mark.skipif(not (shutil.which("git") and shutil.which("bash")),
                                 reason="needs git and bash")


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


def _gate_version() -> str:
    text = (ROOT / "security-watch" / "data-room-gate.sh").read_text(encoding="utf-8")
    m = re.search(r'^GATE_VERSION="([^"]+)"$', text, re.MULTILINE)
    assert m
    return m.group(1)


def test_release_runs_only_on_version_tags() -> None:
    on = WF[WF.index("\non:"):WF.index("\npermissions:")]
    assert 'tags: ["v*"]' in on
    assert "pull_request" not in on and "branches" not in on and "workflow_dispatch" not in on


def test_release_permissions_are_scoped_to_the_job() -> None:
    top = WF[WF.index("\npermissions:"):WF.index("\nconcurrency:")]
    assert [ln.strip() for ln in top.strip().splitlines()] == ["permissions:", "contents: read"]
    for perm in ("contents: write", "id-token: write", "attestations: write"):
        assert perm in WF


def test_release_produces_sbom_and_provenance_attestation() -> None:
    assert "anchore/sbom-action@" in WF and "format: spdx-json" in WF
    assert "actions/attest-build-provenance@" in WF and "subject-path:" in WF
    assert "gh release create" in WF and "--verify-tag" in WF


def _clone_with_tag(tmp: Path, tag: str, version: str) -> Path:
    wc = tmp / ("wc-" + tag)
    subprocess.run(["git", "init", "-q", str(wc)], check=True)
    gate = wc / "security-watch" / "data-room-gate.sh"
    gate.parent.mkdir(parents=True)
    gate.write_text('#!/usr/bin/env bash\nGATE_VERSION="%s"\n' % version, encoding="utf-8")
    (wc / "README.md").write_text("fixture\n", encoding="utf-8")
    env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_AUTHOR_NAME="t",
               GIT_AUTHOR_EMAIL="t@example.invalid", GIT_COMMITTER_NAME="t",
               GIT_COMMITTER_EMAIL="t@example.invalid",
               GIT_AUTHOR_DATE="2026-01-01T00:00:00Z", GIT_COMMITTER_DATE="2026-01-01T00:00:00Z")
    for cmd in (["add", "-A"], ["commit", "-q", "-m", "fixture"], ["tag", tag]):
        subprocess.run(["git", "-C", str(wc)] + cmd, check=True, env=env)
    return wc


def _build(tmp: Path, wc: Path, tag: str, label: str) -> subprocess.CompletedProcess:
    rt = tmp / ("rt-" + label)
    rt.mkdir()
    out = tmp / ("out-" + label)
    out.write_text("", encoding="utf-8")
    script = tmp / "build.sh"
    script.write_text(_step_script("build"), encoding="utf-8")
    env = dict(os.environ, TAG=tag, RUNNER_TEMP=str(rt), GITHUB_OUTPUT=str(out),
               GIT_CONFIG_GLOBAL=os.devnull)
    return subprocess.run(["bash", str(script)], cwd=wc, env=env, capture_output=True,
                          text=True)


@needs_tools
def test_build_is_reproducible_for_a_matching_tag(tmp_path: Path) -> None:
    v = _gate_version()
    wc = _clone_with_tag(tmp_path, "v" + v, v)
    shas = []
    for label in ("a", "b"):
        res = _build(tmp_path, wc, "v" + v, label)
        assert res.returncode == 0, res.stdout + res.stderr
        dist = tmp_path / ("rt-" + label) / "dist"
        name = "vertciti-security-watch-v%s.tar.gz" % v
        sha_line = (dist / (name + ".sha256")).read_text(encoding="utf-8").split()
        assert sha_line[1] == name
        shas.append(sha_line[0])
        listing = subprocess.run(["tar", "-tzf", str(dist / name)], check=True,
                                 capture_output=True, text=True).stdout.split()
        assert "vertciti-security-watch-v%s/security-watch/data-room-gate.sh" % v in listing
    assert shas[0] == shas[1], "two builds of the same tag must be byte-identical"


@needs_tools
@pytest.mark.parametrize("tag,why", [("v9.9.9", "does not match GATE_VERSION"),
                                     ("release-1", "is not vX.Y.Z"),
                                     ("v1.1.0;id", "is not vX.Y.Z")])
def test_build_refuses_a_bad_tag(tmp_path: Path, tag: str, why: str) -> None:
    v = _gate_version()
    wc = _clone_with_tag(tmp_path, "v" + v, v)
    res = _build(tmp_path, wc, tag, "x")
    assert res.returncode != 0 and why in res.stderr, res.stdout + res.stderr
    assert not (tmp_path / "rt-x" / "dist").exists()


def test_ruleset_draft_requires_ivv_verdict_and_allows_no_bypass() -> None:
    rs = json.loads(RULESET.read_text(encoding="utf-8"))
    assert rs["enforcement"] == "active" and rs["bypass_actors"] == []
    rules = {r["type"]: r.get("parameters", {}) for r in rs["rules"]}
    assert {"deletion", "non_fast_forward", "pull_request", "required_status_checks"} <= set(rules)
    checks = {c["context"] for c in rules["required_status_checks"]["required_status_checks"]}
    assert checks == {"Tests (pytest) + lint (ruff)", "Shell scripts (shellcheck)",
                      "Python syntax check (py_compile)", "gitleaks", "ivv/verdict"}
    assert rules["required_status_checks"]["strict_required_status_checks_policy"] is True


def test_gate_pack_doc_names_every_pending_reason_of_the_verdict_script() -> None:
    """The ivv/verdict criteria in the gate-pack doc must track scripts/ivv_verdict.py."""
    doc = (ROOT / "docs" / "GATE-PACK-1205.md").read_text(encoding="utf-8")
    script = (ROOT / "scripts" / "ivv_verdict.py").read_text(encoding="utf-8")
    for phrase in ("no IVV verdict for this head", "but no machine-readable verdict line",
                   "is not from a trusted reviewer", "verdict author is the PR author"):
        assert phrase in script, phrase
        assert phrase in doc, phrase
    assert '"verdict on %s, head is %s"' in script and "verdict on <sha>, head is <head>" in doc
    assert '"verdict cites SOTA v%d.%d < v%d.%d"' in script and "verdict cites SOTA" in doc
    for state in ("`success`", "`failure`", "`pending`"):
        assert state in doc


def test_verdict_job_name_differs_from_the_status_it_posts() -> None:
    """#6 F-2: a check run named ivv/verdict would satisfy the required check by itself.

    The job always succeeds when the script runs, so a required `ivv/verdict` must be
    met only by the commit status the script writes, never by the job's check run.
    """
    wf = (ROOT / ".github" / "workflows" / "ivv-verdict.yml").read_text(encoding="utf-8")
    names = re.findall(r"^    name:\s*(.+)$", wf, re.MULTILINE)
    assert names and "ivv/verdict" not in [n.strip().strip("'\"") for n in names], names
    script = (ROOT / "scripts" / "ivv_verdict.py").read_text(encoding="utf-8")
    assert 'result["context"] = "ivv/verdict"' in script
    rs = json.loads(RULESET.read_text(encoding="utf-8"))
    required = [c["context"] for r in rs["rules"] if r["type"] == "required_status_checks"
                for c in r["parameters"]["required_status_checks"]]
    assert "ivv/verdict" in required and "post-ivv-status" not in required
