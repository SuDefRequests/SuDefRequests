#!/usr/bin/env python3
"""Regenerate the pull request list in README.md.

Replaces the block between the PRS markers with every PR authored by
GITHUB_USER, grouped by merged / open / closed. Uses only the stdlib so the
workflow needs no pip install.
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

groups = {"MERGED": [], "OPEN": [], "CLOSED": []}
for item in items:
    merged = (item.get("pull_request") or {}).get("merged_at")
    state = "MERGED" if merged else item["state"].upper()
    repo = item["repository_url"].split("/repos/")[-1]
    groups[state].append((repo, item["number"], item["title"].strip(), item["html_url"]))

lines = []
for key in ("MERGED", "OPEN", "CLOSED"):
    rows = sorted(groups[key])
    if not rows:
        continue
    lines.append(f"\n**{key.title()}** ({len(rows)})\n")
    for repo, number, title, html_url in rows:
        lines.append(f"- [{repo}#{number}]({html_url}) {title}")

total = len(items)
summary = (f"<details>\n<summary>{total} pull requests · {len(groups['MERGED'])} merged · "
           f"{len(groups['OPEN'])} open · {len(groups['CLOSED'])} closed</summary>\n"
           + "\n".join(lines) + "\n\n</details>\n\n"
           f"[See all on GitHub](https://github.com/search?q=author%3A{USER}+type%3Apr&type=pullrequests)\n")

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
