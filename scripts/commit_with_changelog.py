#!/usr/bin/env python3
"""Cross-platform helper: stage, commit, sync changelog, and amend in one step."""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SYNC_SCRIPT = ROOT / "scripts" / "sync_git_changelog.py"


def run(cmd):
    res = subprocess.run(cmd, cwd=str(ROOT), check=False)
    if res.returncode != 0:
        sys.exit(res.returncode)


def discover_changelog_files():
    files = ["posts.json", "index.html"]
    seen = set(files)

    posts_path = ROOT / "posts.json"
    if posts_path.exists():
        try:
            posts = json.loads(posts_path.read_text(encoding="utf-8"))
            for post in posts:
                url = (post.get("url") or "").strip().replace("\\", "/")
                if url and url not in seen:
                    seen.add(url)
                    files.append(url)
        except Exception:
            pass

    posts_dir = ROOT / "posts"
    if posts_dir.exists():
        for html_file in sorted(posts_dir.glob("*.html")):
            rel = html_file.relative_to(ROOT).as_posix()
            if rel not in seen:
                seen.add(rel)
                files.append(rel)

    return [f for f in files if (ROOT / f).exists()]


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

    # 3. Stage all discovered changelog files and amend the commit in place
    existing = discover_changelog_files()
    if existing:
        run(["git", "add", *existing])
        run(["git", "commit", "--amend", "--no-edit"])

    print("Committed and synced changelog in one step.")


if __name__ == "__main__":
    main()
