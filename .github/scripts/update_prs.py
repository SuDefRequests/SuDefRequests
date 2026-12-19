#!/usr/bin/env python3
"""Regenerate the pull request list in README.md.

Replaces the block between the PRS markers with every PR authored by
GITHUB_USER, grouped by repository. Uses only the stdlib so the workflow
needs no pip install.
"""
import json
import os
import re
import urllib.parse
import urllib.request

USER = os.environ.get("GITHUB_USER", "SuDefRequests")
TOKEN = os.environ.get("GITHUB_TOKEN", "").strip()
README = os.environ.get("README_PATH", "README.md")
START = "<!-- PRS:START -->"
END = "<!-- PRS:END -->"

if not TOKEN:
    print("GITHUB_TOKEN is not set - skipping (add a PROFILE_TOKEN secret to enable).")
    raise SystemExit(0)

query = urllib.parse.quote(f"author:{USER} type:pr")
url = f"https://api.github.com/search/issues?q={query}&per_page=100"
req = urllib.request.Request(
    url,
    headers={
        "Authorization": f"Bearer {TOKEN}",
        "Accept": "application/vnd.github+json",
        "User-Agent": f"{USER}-profile-readme",
    },
)
with urllib.request.urlopen(req) as res:
    items = json.load(res)["items"]

repos = {}
counts = {"MERGED": 0, "OPEN": 0, "CLOSED": 0}
for item in items:
    merged = (item.get("pull_request") or {}).get("merged_at")
    state = "MERGED" if merged else item["state"].upper()
    counts[state] += 1
    repo = item["repository_url"].split("/repos/")[-1]
    repos.setdefault(repo, []).append((state, item["number"], item["title"].strip(), item["html_url"]))

state_order = {"MERGED": 0, "OPEN": 1, "CLOSED": 2}
lines = []
for repo in sorted(repos, key=lambda r: (-len(repos[r]), r.lower())):
    rows = sorted(repos[repo], key=lambda x: (state_order[x[0]], -x[1]))
    owner = repo.split("/")[0]
    icon = f'<img src="https://github.com/{owner}.png?size=32" width="18" height="18" alt="" />'
    lines.append(f"\n**{icon} [{repo}](https://github.com/{repo})** · {len(rows)}\n")
    for state, number, title, html_url in rows:
        lines.append(f"- [#{number}]({html_url}) {title} · _{state.lower()}_")

total = len(items)
summary = (
    f"<details>\n<summary>{total} pull requests across {len(repos)} repositories · "
    f"{counts['MERGED']} merged · {counts['OPEN']} open · {counts['CLOSED']} closed</summary>\n"
    + "\n".join(lines)
    + f"\n\n</details>\n\n[See all on GitHub](https://github.com/search?q=author%3A{USER}+type%3Apr&type=pullrequests)\n"
)

with open(README, encoding="utf-8") as f:
    content = f.read()

if START not in content or END not in content:
    raise SystemExit(f"README is missing the {START} / {END} markers")

new = re.sub(re.escape(START) + r".*?" + re.escape(END), START + "\n" + summary + END, content, flags=re.S)
if new != content:
    with open(README, "w", encoding="utf-8") as f:
        f.write(new)
    print(f"updated {README} with {total} pull requests")
else:
    print("no changes")
