"""ivv/verdict workflow invariants (SOTA VER-3; #6 comment 7923870981).

GitHub blocks pull_request_target by default in public repositories since
2026-12-02, so the PR-event path moved to pull_request (ivv-verdict-trigger.yml)
plus workflow_run (ivv-verdict.yml). These tests keep the property that matters:
the status is decided only by default-branch code and GitHub-set event fields,
never by anything a PR can write.
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WF = ROOT / ".github" / "workflows"
HANDLER = (WF / "ivv-verdict.yml").read_text(encoding="utf-8")
TRIGGER = (WF / "ivv-verdict-trigger.yml").read_text(encoding="utf-8")


def _code(text: str) -> str:
    """The workflow without comment lines."""
    return "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))


def _run_blocks(text: str) -> list[str]:
    """Bodies of every `run: |` block."""
    blocks, lines, i = [], text.splitlines(), 0
    while i < len(lines):
        m = re.match(r"^(\s*)run:\s*\|", lines[i])
        if m:
            indent, body = len(m.group(1)), []
            i += 1
            while i < len(lines) and (not lines[i].strip() or len(lines[i]) - len(lines[i].lstrip()) > indent):
                body.append(lines[i])
                i += 1
            blocks.append("\n".join(body))
            continue
        i += 1
    return blocks


def test_no_workflow_uses_pull_request_target() -> None:
    """The event is blocked by default in public repos; nothing may depend on it."""
    for wf in sorted(WF.glob("*.yml")):
        assert "pull_request_target" not in _code(wf.read_text(encoding="utf-8")), wf.name


def test_handler_runs_on_workflow_run_of_the_trigger_and_on_comments() -> None:
    name = re.search(r"^name:\s*(.+)$", TRIGGER, re.MULTILINE).group(1).strip()
    assert re.search(r"^\s*workflow_run:\s*$", HANDLER, re.MULTILINE)
    assert f'workflows: ["{name}"]' in HANDLER
    assert re.search(r"^\s*issue_comment:\s*$", HANDLER, re.MULTILINE)


def test_trigger_runs_on_pull_request_with_no_permissions_and_no_code() -> None:
    code = _code(TRIGGER)
    assert re.search(r"^\s*pull_request:\s*$", code, re.MULTILINE)
    assert re.search(r"^permissions:\s*\{\}\s*$", code, re.MULTILINE)
    assert "uses:" not in code          # no checkout, no artifact upload
    assert "secrets." not in code


def test_handler_checks_out_only_the_default_branch() -> None:
    assert "ref: ${{ github.event.repository.default_branch }}" in HANDLER
    assert "persist-credentials: false" in HANDLER
    assert "artifact" not in _code(HANDLER)   # nothing from the trigger run is read


def test_handler_shell_never_interpolates_expressions() -> None:
    """Event fields reach the shell only through env, never inline."""
    blocks = _run_blocks(HANDLER)
    assert blocks
    for body in blocks:
        assert "${{" not in body, body


def test_handler_accepts_only_a_pr_whose_head_is_the_triggering_sha() -> None:
    assert "RUN_HEAD_SHA: ${{ github.event.workflow_run.head_sha }}" in HANDLER
    assert 'select(.head.sha == $sha)' in HANDLER
    assert '[ "$head" != "$RUN_HEAD_SHA" ]' in HANDLER


def test_handler_job_name_differs_from_the_status_context() -> None:
    """F-2 (#6): a check run named ivv/verdict could stand in for the status."""
    names = re.findall(r"^\s{4}name:\s*(\S+)", HANDLER, re.MULTILINE)
    assert names and "ivv/verdict" not in names
    assert "ivv/verdict" not in re.findall(r"^\s{4}name:\s*(\S+)", TRIGGER, re.MULTILINE)


def test_handler_keeps_least_privilege_and_distinct_author() -> None:
    assert re.search(r"^permissions:\s*\n\s+contents:\s*read\s*$", HANDLER, re.MULTILINE)
    assert re.search(r"^\s+statuses:\s*write\s*$", HANDLER, re.MULTILINE)
    assert re.search(r'^\s*IVV_REQUIRE_DISTINCT_AUTHOR:\s*"1"', HANDLER, re.MULTILINE)


def _concurrency() -> dict[str, str]:
    """The handler job's `concurrency:` block as key -> value."""
    m = re.search(r"^(\s+)concurrency:\s*\n((?:\1\s+\S.*\n)+)", HANDLER, re.MULTILINE)
    assert m, HANDLER
    return dict(re.findall(r"^\s+([\w-]+):\s*(\S+)", m.group(2), re.MULTILINE))


def test_verdict_runs_never_overlap_and_are_never_dropped() -> None:
    """#55 evaluation 7927230883 and #56 evaluation 7930229648.

    Runs for one PR must not overlap (older POST overwriting a newer verdict),
    and no run may be cancelled or replaced: with the default `queue: single`
    an event on any PR in the group would drop another PR's pending run.
    """
    c = _concurrency()
    assert "${{" not in c["group"]               # one group: workflow_run and issue_comment runs serialise
    assert c["cancel-in-progress"] == "false"
    assert c.get("queue") == "max", c            # pending runs are queued, not replaced


def test_readme_records_the_53_residual() -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "7468992312" in readme and "#53" in readme
