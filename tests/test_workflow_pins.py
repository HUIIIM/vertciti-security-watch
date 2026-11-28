"""Workflow pinning invariants (SOTA SEC-A5; PR #34).

CodeQL refuses to run when its steps come from different codeql-action versions
("Loaded a configuration file for version '4.39.1', but running version
'4.39.3'"), which is why Dependabot's one-step-per-PR bumps #29 and #31 could
never go green. These tests keep every github/codeql-action step on one commit,
keep every third-party action pinned to a full SHA, and keep the Dependabot
group that bumps the codeql-action steps together.
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORKFLOWS = sorted((ROOT / ".github" / "workflows").glob("*.yml"))
USES = re.compile(r"^\s*(?:-\s+)?uses:\s*([^\s#]+)(?:\s*#\s*(\S+))?", re.MULTILINE)


def _uses() -> list[tuple[str, str, str, str]]:
    """(workflow, action, ref, comment) for every `uses:` line."""
    out = []
    for wf in WORKFLOWS:
        for m in USES.finditer(wf.read_text(encoding="utf-8")):
            ref = m.group(1)
            if ref.startswith("./"):
                continue
            action, _, sha = ref.partition("@")
            out.append((wf.name, action, sha, m.group(2) or ""))
    return out


def test_every_action_is_pinned_to_a_full_sha() -> None:
    bad = [(wf, a, sha) for wf, a, sha, _ in _uses() if not re.fullmatch(r"[0-9a-f]{40}", sha)]
    assert not bad, bad


def test_every_pin_carries_a_version_comment() -> None:
    bad = [(wf, a) for wf, a, _, comment in _uses() if not comment.startswith("v")]
    assert not bad, bad


def test_all_codeql_action_steps_share_one_commit() -> None:
    pins = {(wf, a, sha, c) for wf, a, sha, c in _uses() if a.startswith("github/codeql-action/")}
    assert pins, "no codeql-action steps found"
    assert len({sha for _, _, sha, _ in pins}) == 1, sorted(pins)
    assert len({c for _, _, _, c in pins}) == 1, sorted(pins)


def test_codeql_action_steps_are_grouped_in_dependabot() -> None:
    text = (ROOT / ".github" / "dependabot.yml").read_text(encoding="utf-8")
    assert re.search(r'patterns:\s*\[\s*"github/codeql-action\*"\s*\]', text), text
