"""Decoded view of the data room for gate 1 (#6 §3 E: encoding bypass).

The gate's rules are grep -E patterns over raw file text. Text that is encoded or
split survives them untouched: a token with a zero-width space inside, written in
fullwidth letters, as HTML entities, percent-encoded, base64-encoded or broken
across two lines, all passed with exit 0 (reproduced 2026-11-28).

`build` writes two mirrors of every text file, each with the same relative path
and the same number of lines as the original. In `norm/`, mirror line i holds
only what decoding *adds* for original line i, joined by " | ":
  - the normalised line, if it differs from the original: invisible format
    characters (Unicode category Cf: zero-width space/joiners, soft hyphen, BOM,
    bidi controls, word joiner) removed, HTML entities and percent-escapes
    (twice) decoded, then NFKC (fullwidth -> ASCII and other compatibility forms);
  - every base64 / base64url run of 20+ characters in the line that decodes to
    mostly-printable UTF-8, itself normalised;
In `join/`, mirror line i is line i joined to line i+1 with the whitespace at
the seam removed, normalised (catches a token split across two lines).
The gate runs its FAIL-level rules (1-4) over the originals and both mirrors.

`filter` turns the hits back into hits on the originals (path NUL
lineno:<original line> LF, the gate's RAW format), so the allowlist, masking and
run record treat them like any other hit:
  - a `norm/` hit at line i is kept unless the plain scan already hit line i;
  - a `join/` hit at line i is kept only if neither line i nor i+1 has a plain or
    `norm/` hit for the same rule. String containment cannot tell a split token
    from a whole one that the join merely extends ("ghp_x...x" + "next" matches
    as "ghp_x...xnext"), so the test is per line, not per match.

CLI:
    python3 decode_view.py build <DATA_DIR> <FILES_NUL_LIST> <MIRROR_DIR>
    python3 decode_view.py filter <DATA_DIR> <MIRROR_DIR> <PLAIN_HITS> <NORM_HITS> <JOIN_HITS> > raw
  (hit files: grep -Z -r -n output over DATA_DIR, MIRROR_DIR/norm, MIRROR_DIR/join)
"""

from __future__ import annotations

import base64
import binascii
import html
import os
import re
import sys
import unicodedata
from urllib.parse import unquote

SEP = " | "
MAX_LINE = 100_000          # longer lines are only normalised, not base64-scanned
B64 = re.compile(r"[A-Za-z0-9+/_-]{20,}={0,2}")


def _strip_format(s: str) -> str:
    return "".join(ch for ch in s if unicodedata.category(ch) != "Cf")


def normalise(s: str) -> str:
    s = _strip_format(s)
    s = html.unescape(s)
    if "%" in s:
        s = unquote(unquote(s, errors="surrogateescape"), errors="surrogateescape")
    s = unicodedata.normalize("NFKC", s)
    return _strip_format(s)   # NFKC or entities can yield format characters again


def _printable(s: str) -> bool:
    if not s:
        return False
    ok = sum(1 for ch in s if ch.isprintable() or ch in "\t\n\r")
    return ok / len(s) >= 0.9


def _b64_decodes(line: str) -> list[str]:
    out = []
    if len(line) > MAX_LINE:
        return out
    for m in B64.finditer(line):
        run = m.group(0)
        for alt in (False, True):
            try:
                data = (base64.urlsafe_b64decode if alt else base64.b64decode)(
                    run + "=" * (-len(run) % 4))
                text = data.decode("utf-8")
            except (binascii.Error, ValueError, UnicodeDecodeError):
                continue
            if _printable(text):
                out.append(normalise(text.replace("\r", " ").replace("\n", " ")))
                break
    return out


def extras(lines: list[str], i: int) -> str:
    """What decoding adds for line i (empty when nothing changes)."""
    line = lines[i]
    parts = []
    norm = normalise(line)
    if norm != line:
        parts.append(norm)
    parts.extend(_b64_decodes(norm))
    return SEP.join(p.replace("\n", " ") for p in parts)


def seam(lines: list[str], i: int) -> str:
    """Line i joined to line i+1 across the line break (empty for the last line)."""
    if i + 1 >= len(lines):
        return ""
    return normalise(lines[i].rstrip() + lines[i + 1].lstrip()).replace("\n", " ")


def _read_lines(path: str) -> list[str]:
    with open(path, encoding="utf-8", errors="surrogateescape", newline="") as f:
        return f.read().splitlines()


def build(data_dir: str, files_list: str, mirror: str) -> int:
    with open(files_list, "rb") as f:
        paths = [p.decode("utf-8", "surrogateescape") for p in f.read().split(b"\0") if p]
    for path in paths:
        rel = os.path.relpath(path, data_dir)
        try:
            with open(path, "rb") as f:
                head = f.read(8192)
            if b"\0" in head:
                continue  # binary: the gate already FAILs it as unscannable
            lines = _read_lines(path)
        except OSError:
            continue      # unreadable: the gate's grep exit code already FAILs it
        for sub, fn in (("norm", extras), ("join", seam)):
            dest = os.path.join(mirror, sub, rel)
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with open(dest, "w", encoding="utf-8", errors="surrogateescape", newline="\n") as out:
                for i in range(len(lines)):
                    out.write(fn(lines, i) + "\n")
    return 0


def _hit_lines(stream: bytes, root: str) -> set[tuple[str, int]]:
    """{(relative path, line number)} from grep -Z -n output under root."""
    out = set()
    for rec in stream.split(b"\n"):
        path, sep, rest = rec.partition(b"\0")
        lineno = rest.partition(b":")[0]
        if sep and lineno.isdigit():
            out.add((os.path.relpath(path.decode("utf-8", "surrogateescape"), root), int(lineno)))
    return out


def filter_hits(data_dir: str, mirror: str, plain: bytes, norm: bytes, join: bytes) -> bytes:
    p = _hit_lines(plain, data_dir)
    n = _hit_lines(norm, os.path.join(mirror, "norm")) - p
    j = {(rel, i) for rel, i in _hit_lines(join, os.path.join(mirror, "join"))
         if not ({(rel, i), (rel, i + 1)} & (p | n | _hit_lines(norm, os.path.join(mirror, "norm"))))}
    out = bytearray()
    cache: dict[str, list[str]] = {}
    for rel, i in sorted(n | j):
        orig = os.path.join(data_dir, rel)
        if orig not in cache:
            try:
                cache[orig] = _read_lines(orig)
            except OSError:
                cache[orig] = []
        lines = cache[orig]
        if not 1 <= i <= len(lines):
            continue
        out += orig.encode("utf-8", "surrogateescape") + b"\0" + str(i).encode() + b":" \
            + lines[i - 1].encode("utf-8", "surrogateescape") + b"\n"
    return bytes(out)


def main(argv: list[str]) -> int:
    if len(argv) == 5 and argv[1] == "build":
        return build(argv[2], argv[3], argv[4])
    if len(argv) == 7 and argv[1] == "filter":
        streams = []
        for path in argv[4:7]:
            with open(path, "rb") as f:
                streams.append(f.read())
        sys.stdout.buffer.write(filter_hits(argv[2], argv[3], *streams))
        return 0
    print(__doc__.split("CLI:", 1)[1].strip(), file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
