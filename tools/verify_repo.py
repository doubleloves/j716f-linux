#!/usr/bin/env python3
"""Sanity checks for the J716F public repository.

- relative Markdown links resolve
- no private network identifiers / secrets in tracked text files
- no accidentally huge file

Run from anywhere: python3 tools/verify_repo.py
"""
import pathlib
import re
import sys
import urllib.parse

ROOT = pathlib.Path(__file__).resolve().parent.parent
SKIP_DIRS = {".git"}
TEXT_SUFFIXES = {".md", ".py", ".sh", ".service", ".conf", ".desktop", ".txt",
                 ".patch", ".csv", ".c", ".h", ".series"}

bad_links = []
bad_patterns = []
big = []

ip_pat = re.compile(r"\b(?:10|192\.168|172\.(?:1[6-9]|2\d|3[01]))\.\d+\.\d+\.\d+\b")
mac_pat = re.compile(r"\b(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}\b")
secret_pat = re.compile(r"BEGIN (?:RSA |OPENSSH |PRIVATE )?PRIVATE KEY|api[_-]?key|client_secret|access_token|j716f_alt|j716f_ed25519", re.I)
names_pat = re.compile(r"ChinaNet|SZ180797|GIANNET|HA1HKFT4")

for p in ROOT.rglob("*"):
    if not p.is_file():
        continue
    if any(part in SKIP_DIRS for part in p.parts):
        continue
    if p.stat().st_size > 5 * 1024 * 1024:
        big.append((str(p.relative_to(ROOT)), p.stat().st_size))
    if p.suffix.lower() not in TEXT_SUFFIXES:
        continue
    try:
        text = p.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        continue
    if p.suffix.lower() == ".md":
        # Ignore links inside fenced code blocks and inline code.
        no_code = re.sub(r"```.*?```", "", text, flags=re.S)
        no_code = re.sub(r"`[^`\n]*`", "", no_code)
        for m in re.finditer(r"\]\(([^)]+)\)", no_code):
            target = m.group(1).strip()
            if target.startswith(("http://", "https://", "#", "mailto:")):
                continue
            target = target.split("#", 1)[0]
            if not target:
                continue
            target = urllib.parse.unquote(target)
            if not (p.parent / target).resolve().exists():
                bad_links.append((str(p.relative_to(ROOT)), target))
    for name, pat in (("private-ip", ip_pat), ("mac", mac_pat),
                      ("secret", secret_pat), ("ssid/serial", names_pat)):
        for m in pat.finditer(text):
            # This file and the notes sanitizer patterns are metadata, not data.
            if str(p).endswith("tools/verify_repo.py") or str(p).endswith("06-publish.md"):
                continue
            bad_patterns.append((name, str(p.relative_to(ROOT)), m.group(0)[:60]))

print("markdown files:", sum(1 for p in ROOT.rglob("*.md") if ".git" not in p.parts))
print("bad links:", len(bad_links))
for x in bad_links[:30]:
    print("  LINK", x)
print("pattern hits:", len(bad_patterns))
for x in bad_patterns[:50]:
    print("  HIT", x)
print("files >5MB:", len(big))
for x in big[:20]:
    print("  BIG", x)

if bad_links or bad_patterns or big:
    sys.exit(1)
print("OK")
