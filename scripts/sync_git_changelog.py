#!/usr/bin/env python3
"""Sync post created/updated dates and changelog entries from local git history."""
import argparse
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def run_git(args):
    res = subprocess.run(
        ["git", "-C", str(ROOT), *args],
        capture_output=True,
        text=True,
        check=False,
    )
    if res.returncode != 0:
        return ""
    return res.stdout.strip()


def get_file_commits(rel_path, limit=None, follow=True):
    # Full history by default (no -n cap) so it goes back to the initial commit.
    cmd = ["log", "--date=short", "--pretty=format:%ad|%s"]
    if limit is not None:
        cmd.append(f"-n{limit}")
    if follow:
        cmd.append("--follow")
    cmd.extend(["--", rel_path])
    out = run_git(cmd)
    entries = []
    for line in out.splitlines():
        parts = line.split("|", 1)
        if len(parts) == 2:
            date_str, subject = parts
            entries.append({
                "date": date_str.strip(),
                "text": subject.strip(),
            })
    return entries


def get_initial_commit_date(rel_path):
    # Earliest commit touching this file (initial commit date)
    out = run_git(["log", "--reverse", "--follow", "--date=short", "--pretty=format:%ad", "--", rel_path])
    lines = [ln.strip() for ln in out.splitlines() if ln.strip()]
    return lines[0] if lines else None


def get_latest_commit_date(rel_path):
    out = run_git(["log", "-n1", "--follow", "--date=short", "--pretty=format:%ad", "--", rel_path])
    return out.strip() or None


def format_tree_lines(changelog):
    """Keep dates newest-first (descending) and reverse items within each date to ascending."""
    if not changelog:
        return []
    grouped = []
    by_date = {}
    for item in changelog:
        d = item.get("date", "")
        txt = item.get("text", "")
        if d not in by_date:
            grp = {"date": d, "items": [txt]}
            by_date[d] = grp
            grouped.append(grp)
        else:
            by_date[d]["items"].append(txt)

    grouped.sort(key=lambda g: g["date"], reverse=True)

    lines = []
    for g_idx, grp in enumerate(grouped):
        items_asc = list(reversed(grp["items"]))
        is_last_date = (g_idx == len(grouped) - 1)
        date_prefix = "└── " if is_last_date else "├── "
        child_pad = "    " if is_last_date else "│   "
        if len(items_asc) == 1:
            lines.append(f"{date_prefix}{grp['date']}: {items_asc[0]}")
        else:
            lines.append(f"{date_prefix}{grp['date']}/")
            for i_idx, sub_txt in enumerate(items_asc):
                branch = "└── " if i_idx == len(items_asc) - 1 else "├── "
                lines.append(f"{child_pad}{branch}{sub_txt}")
    return lines


def sync_posts(limit=None, follow=True):
    posts_path = ROOT / "posts.json"
    index_path = ROOT / "index.html"
    if not posts_path.exists():
        raise SystemExit("posts.json not found")

    if not run_git(["rev-parse", "--git-dir"]):
        print("No .git repository found here; keeping existing metadata in posts.json.")
        return

    posts = json.loads(posts_path.read_text(encoding="utf-8"))
    for post in posts:
        url = post.get("url", "")
        commits = get_file_commits(url, limit=limit, follow=follow)
        initial_date = get_initial_commit_date(url)
        latest_date = get_latest_commit_date(url)
        if initial_date:
            post["created"] = initial_date
        if latest_date:
            post["updated"] = latest_date
        if commits:
            post["changelog"] = commits

    posts_path.write_text(json.dumps(posts, indent=2) + "\n", encoding="utf-8")

    if index_path.exists() and posts:
        first = posts[0]
        html = index_path.read_text(encoding="utf-8")
        tree_lines = format_tree_lines(first.get("changelog") or [])
        if tree_lines:
            escaped_lines = "\n".join(
                line.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
                for line in tree_lines
            )
            new_pre = f'<pre class="post-changelog-tree">\n{escaped_lines}\n            </pre>'
            html, count = re.subn(
                r'<pre class="post-changelog-tree">.*?</pre>',
                new_pre,
                html,
                count=1,
                flags=re.S,
            )
            if count:
                index_path.write_text(html, encoding="utf-8")

    # Stamp initial commit date into posts/planning-road-trip.html header if available
    plan_path = ROOT / "posts" / "planning-road-trip.html"
    first_created = posts[0].get("created") if posts else None
    if plan_path.exists() and first_created:
        p_html = plan_path.read_text(encoding="utf-8")
        p_html, p_count = re.subn(
            r'(<span id="postCreatedDate">).*?(</span>)',
            rf'\1 &bull; Created {first_created}\2',
            p_html,
            count=1,
        )
        if p_count:
            plan_path.write_text(p_html, encoding="utf-8")

    print("Synced posts.json, index.html, and planning-road-trip.html from full git history.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Sync changelog and initial commit date from git.")
    parser.add_argument("--limit", type=int, default=None, help="Optional cap on commits (default: all commits).")
    parser.add_argument("--no-follow", action="store_true", help="Do not follow file renames across git history.")
    args = parser.parse_args()
    sync_posts(limit=args.limit, follow=not args.no_follow)
