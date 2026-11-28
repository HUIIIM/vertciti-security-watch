"""CI configuration invariants (PR #35; #6 §3.7, §3.8).

Two ways the checks used to report green without having run:
  - the gate 3 browser tests skip without a browser, so on a runner without one
    every test "passed" by skipping (#6 §3.7: 12 skipped in CI);
  - `cancel-in-progress: true` also applied to pushes to main, so a newer merge
    cancelled the previous merge's run and main commits went unchecked
    (43deff6, 365cc97; #6 §3.8).
These tests pin the CI shape that rules both out.
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CI = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")


def _job(name: str) -> str:
    """Text of one top-level job block in ci.yml."""
    m = re.search(r"^  %s:\n(.*?)(?=^  [A-Za-z0-9_-]+:\n|\Z)" % re.escape(name), CI,
                  re.MULTILINE | re.DOTALL)
    assert m, "job %r missing from ci.yml" % name
    return m.group(1)


def test_main_runs_are_never_cancelled() -> None:
    m = re.search(r"^\s*cancel-in-progress:\s*(.+)$", CI, re.MULTILINE)
    assert m, "no cancel-in-progress setting"
    assert m.group(1).strip() == "${{ github.event_name == 'pull_request' }}", m.group(1)


def test_gate3_browser_job_runs_the_browser_tests() -> None:
    job = _job("gate3-browser")
    assert "tests/test_gate3_browser.py" in job
    assert re.search(r'GATE3_BROWSER_REQUIRED:\s*"1"', job), "missing browser must fail, not skip"
    assert "TOUCH_TARGET_CHROME:" in job


def test_gate3_browser_job_installs_hash_locked_deps() -> None:
    job = _job("gate3-browser")
    assert "--require-hashes -r requirements-gate3.txt" in job
    lock = (ROOT / "requirements-gate3.txt").read_text(encoding="utf-8")
    pinned = re.findall(r"^([a-z0-9_.-]+)==\S+ \\$", lock, re.MULTILINE | re.IGNORECASE)
    assert "playwright" in [p.lower() for p in pinned]
    blocks = re.split(r"\n(?=[a-z0-9_.-]+==)", lock, flags=re.IGNORECASE)
    for block in blocks:
        if "==" in block.splitlines()[0]:
            assert "--hash=sha256:" in block, block.splitlines()[0]


def test_gate3_browser_job_keeps_the_chromium_sandbox() -> None:
    # the job lifts Ubuntu's AppArmor userns restriction instead of turning the sandbox off
    job = _job("gate3-browser")
    assert "apparmor_restrict_unprivileged_userns" in job
    assert "TOUCH_TARGET_NO_SANDBOX" not in job


def test_required_browser_flag_is_honoured_by_the_tests() -> None:
    src = (ROOT / "tests" / "test_gate3_browser.py").read_text(encoding="utf-8")
    assert 'os.environ.get("GATE3_BROWSER_REQUIRED") == "1"' in src
    assert "not AVAILABLE and not REQUIRED" in src
