#!/usr/bin/env python3
"""Cross-platform helper: stage, commit, sync changelog, and amend in one step."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SYNC_SCRIPT = ROOT / "scripts" / "sync_git_changelog.py"
CHANGELOG_FILES = ["posts.json", "index.html", "posts/planning-road-trip.html"]


def run(cmd):
    res = subprocess.run(cmd, cwd=str(ROOT), check=False)
    if res.returncode != 0:
        sys.exit(res.returncode)


def main():
    if len(sys.argv) < 2 or not " ".join(sys.argv[1:]).strip():
        print('Usage: python3 scripts/commit_with_changelog.py "Your commit message"')
        sys.exit(1)

    message = " ".join(sys.argv[1:]).strip()

    # 1. Stage all changes and create the initial commit
    run(["git", "add", "-A"])
    run(["git", "commit", "-m", message])

    # 2. Sync changelog from git history using the same Python interpreter
    run([sys.executable, str(SYNC_SCRIPT)])

    # 3. Stage updated changelog files and amend the commit in place
    existing = [f for f in CHANGELOG_FILES if (ROOT / f).exists()]
    if existing:
        run(["git", "add", *existing])
        run(["git", "commit", "--amend", "--no-edit"])

    print("Committed and synced changelog in one step.")


if __name__ == "__main__":
    main()
