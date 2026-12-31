#!/usr/bin/env python3
"""Look for secrets and private details before they get published.

Usage:
  check_secrets.py --staged    staged changes (git hook)
  check_secrets.py --tracked   every tracked file
  check_secrets.py --history   every line ever added (CI)

Private terms (your own domains, names, addresses) go into `.privacy-denylist`,
one per line. That file is git-ignored so that the list does not become the
leak. Findings are only ever printed redacted.
"""

from __future__ import annotations

import argparse
import math
import re
import subprocess
import sys
from collections import Counter
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import NamedTuple


class Finding(NamedTuple):
    where: str
    rule: str
    excerpt: str


RULES: dict[str, re.Pattern[str]] = {
    "private key": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "age key": re.compile(r"AGE-SECRET-KEY-1[0-9A-Z]{20,}"),
    "GitHub token": re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})"),
    "AWS key": re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
    "Google key": re.compile(r"\bAIza[0-9A-Za-z_\-]{35}"),
    "AI provider key": re.compile(r"\bsk-(?:ant-|proj-)?[A-Za-z0-9_\-]{20,}"),
    "JWT": re.compile(r"\beyJ[A-Za-z0-9_\-]{10,}\.eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}"),
    "credentials in URL": re.compile(r"[a-z][a-z0-9+]*://[^/\s:@'\"]+:(?P<value>[^/\s@'\"]+)@"),
}
ASSIGNMENT = re.compile(
    r"(?i)\b[\w\-]*(?:key|secret|token|passw(?:or)?d|credential)[\w\-]*\b['\"]?\s*[:=]\s*"
    r"['\"]?(?P<value>[A-Za-z0-9+/=_\-]{16,})"
)
# Obviously made-up values for tests and templates.
PLACEHOLDER = re.compile(r"(?i)^(?:test|dummy|example|changeme|placeholder|postgres)[\w\-]*$")
FORBIDDEN_FILES = re.compile(
    r"(?:^|/)(?:\.env(?!\.example$)(?:\..+)?|stack\.env|age-key.*\.txt|\.privacy-denylist|id_(?:rsa|ed25519)"
    r"|.+\.(?:pem|p12|key|age|dump))$"
)
LOCKFILES = re.compile(r"(?:^|/)(?:uv\.lock|package-lock\.json)$")


def entropy(text: str) -> float:
    counts = Counter(text)
    return -sum(n / len(text) * math.log2(n / len(text)) for n in counts.values())


def redact(value: str) -> str:
    return f"{value[:3]}… ({len(value)} chars)"


def scan_line(line: str, denylist: Iterable[str] = ()) -> Iterator[tuple[str, str]]:
    for rule, pattern in RULES.items():
        for match in pattern.finditer(line):
            value = match.groupdict().get("value") or match.group(0)
            if not PLACEHOLDER.match(value) and not value.startswith(("$", "{", "<")):
                yield rule, redact(value)
    for match in ASSIGNMENT.finditer(line):
        value = match.group("value")
        looks_random = entropy(value) >= 3.3 and any(c.isdigit() for c in value)
        if looks_random and not PLACEHOLDER.match(value):
            yield "secret assignment", redact(value)
    lowered = line.casefold()
    for term in denylist:
        if term.casefold() in lowered:
            yield "private term", redact(term)


def load_denylist(root: Path) -> list[str]:
    path = root / ".privacy-denylist"
    if not path.exists():
        return []
    lines = (raw.strip() for raw in path.read_text(encoding="utf-8").splitlines())
    return [line for line in lines if line and not line.startswith("#")]


def git(root: Path, *args: str) -> str:
    done = subprocess.run(["git", *args], cwd=root, capture_output=True, check=True)  # noqa: S603, S607
    return done.stdout.decode("utf-8", errors="replace")


def check_name(name: str) -> Iterator[Finding]:
    if FORBIDDEN_FILES.search(name):
        yield Finding(name, "file must not be committed", "")


def scan_tracked(root: Path, denylist: list[str]) -> Iterator[Finding]:
    for name in filter(None, git(root, "ls-files", "-z").split("\0")):
        yield from check_name(name)
        path = root / name
        if LOCKFILES.search(name) or not path.is_file():
            continue
        text = path.read_bytes().decode("utf-8", errors="replace")
        for number, line in enumerate(text.splitlines(), 1):
            for rule, excerpt in scan_line(line, denylist):
                yield Finding(f"{name}:{number}", rule, excerpt)


def scan_patch(patch: str, denylist: list[str]) -> Iterator[Finding]:
    name, commit = "?", ""
    for line in patch.splitlines():
        if line.startswith("commit "):
            commit = line.split()[1][:9] + " "
        elif line.startswith("+++ "):
            name = line[4:].removeprefix("b/")
            if name != "/dev/null":
                yield from (f._replace(where=commit + f.where) for f in check_name(name))
        elif line.startswith("+") and not LOCKFILES.search(name):
            for rule, excerpt in scan_line(line[1:], denylist):
                yield Finding(f"{commit}{name}", rule, excerpt)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    mode = parser.add_mutually_exclusive_group(required=True)
    for name in ("staged", "tracked", "history"):
        mode.add_argument(f"--{name}", action="store_true")
    options = parser.parse_args(argv)
    root = Path(git(Path.cwd(), "rev-parse", "--show-toplevel").strip())
    denylist = load_denylist(root)
    if options.tracked:
        findings = list(scan_tracked(root, denylist))
    elif options.staged:
        findings = list(scan_patch(git(root, "diff", "--cached", "--no-color", "-U0"), denylist))
    else:
        patch = git(root, "log", "--all", "-p", "--no-color", "-U0", "--no-ext-diff")
        findings = list(scan_patch(patch, denylist))
    for finding in findings:
        print(f"{finding.where}: {finding.rule} {finding.excerpt}".rstrip(), file=sys.stderr)
    if findings:
        print(f"\n{len(findings)} finding(s). Resolve them before publishing.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
