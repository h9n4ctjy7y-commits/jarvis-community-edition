"""Check staged files and reachable Git trees, reporting only finding types and paths."""
from hashlib import sha256
from pathlib import PurePosixPath
import re
import subprocess
import sys

FILES = set("""
.env.example .gitattributes .gitignore AGENTS.md CHANGELOG.md CODE_OF_CONDUCT.md
CONTRIBUTING.md LICENSE README.md RELEASE_NOTES.md ROADMAP.md SECURITY.md
install.bat start.bat pyproject.toml docs/DEPENDENCIES.md docs/demo.png
.github/ISSUE_TEMPLATE/bug.md .github/ISSUE_TEMPLATE/feature.md
.github/pull_request_template.md .github/workflows/ci.yml
community/__init__.py community/__main__.py community/apps.py community/providers.py
community/server.py community/voice.py community/web/app.js community/web/index.html
community/web/mic.js community/web/style.css community/web/worklet.js
tests/audit_release.py tests/test_community.py tests/test_voice_ui.mjs
""".split())

DEMO_SCREENSHOT_SHA256 = "bb35427603bd18da927649c71a80e138c03b05267fc3ac3522ad8df28fdeae99"

RULES = {
    "private key": r"(?m)^-----BEGIN (?:[A-Z ]+ )?PRIVATE KEY-----$",
    "provider or GitHub token": r"\b(?:sk-[A-Za-z0-9_-]{18,}|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|xox[baprs]-[A-Za-z0-9-]{15,})\b",
    "cloud access key": r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b",
    "signed URL": r"https?://[^\s]+[?&](?:access_token|client_secret|sig|X-Amz-Signature)=[A-Za-z0-9_.-]{10,}",
    "URL credentials": r"https?://[^\s/@:]+:[^\s/@]+@[^\s/]+",
    "user home path": r"(?i)(?:[A-Z]:[\\/](?:Users|Documents and Settings)[\\/]|/(?:home|Users)/)[A-Za-z0-9_.-]+",
    "email address": r"(?i)[A-Z0-9_.+%-]+@[A-Z0-9.-]+\.[A-Z]{2,}",
    "private IPv4 address": r"\b(?:10\.\d{1,3}|192\.168|172\.(?:1[6-9]|2[0-9]|3[01]))\.\d{1,3}\.\d{1,3}\b",
    "literal credential assignment": r"(?im)^\s*(?:password|access_token|api_key|client_secret)\s*=\s*['\x22]?[A-Za-z0-9_./+!$%-]{12,}",
}


def git(*args):
    return subprocess.check_output(["git", *args])


def records(raw, tree=False):
    for record in filter(None, raw.split(b"\0")):
        info, path = record.split(b"\t", 1)
        fields = info.decode("ascii").split()
        yield fields[0], fields[2 if tree else 1], path.decode("utf-8")


def inspect(entries, visited, findings):
    count = 0
    for mode, blob, path in entries:
        count += 1
        if path not in FILES or mode not in ("100644", "100755"):
            label = path if path in FILES else f"{PurePosixPath(path).suffix or '(no extension)'} file"
            findings.add(("unapproved path or mode", label))
            continue
        if (blob, path) in visited:
            continue
        visited.add((blob, path))
        contents = git("cat-file", "blob", blob)
        if path == "docs/demo.png":
            if sha256(contents).hexdigest() != DEMO_SCREENSHOT_SHA256:
                findings.add(("unreviewed screenshot", path))
            continue
        try:
            if len(contents) > 250000 or b"\0" in contents:
                raise ValueError
            source = contents.decode("utf-8")
        except ValueError:
            findings.add(("binary, invalid UTF-8 or oversized text", path))
            continue
        for kind, pattern in RULES.items():
            if re.search(pattern, source):
                findings.add((kind, path))
    return count


def main():
    visited, findings = set(), set()
    index = tuple(records(git("ls-files", "-s", "-z")))
    count = inspect(index, visited, findings)
    missing = FILES - {path for _, _, path in index}
    findings.update(("missing release file", path) for path in missing)
    commits = git("rev-list", "--all").decode("ascii").split()
    for commit in commits:
        inspect(records(git("ls-tree", "-r", "-z", commit), tree=True), visited, findings)
    for kind, path in sorted(findings):
        print(f"{kind}: {path}")
    print(f"Release audit: {count} index paths, {len(commits)} commits, {len(visited)} unique path/blob pairs, "
          f"{len(findings)} findings")
    return bool(findings)


if __name__ == "__main__":
    sys.exit(main())
