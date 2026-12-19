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

# Repositories left out of the list on purpose.
EXCLUDE = {"Kunal1819/ric-backend"}

if not TOKEN:
    print("GITHUB_TOKEN is not set - skipping (add a PROFILE_TOKEN secret to enable).")
    raise SystemExit(0)


def api(path):
    req = urllib.request.Request(
        f"https://api.github.com{path}",
        headers={
            "Authorization": f"Bearer {TOKEN}",
            "Accept": "application/vnd.github+json",
            "User-Agent": f"{USER}-profile-readme",
        },
    )
    with urllib.request.urlopen(req) as res:
        return json.load(res)


query = urllib.parse.quote(f"author:{USER} type:pr")
items = api(f"/search/issues?q={query}&per_page=100")["items"]

repos = {}
counts = {"MERGED": 0, "OPEN": 0, "CLOSED": 0}
for item in items:
    repo = item["repository_url"].split("/repos/")[-1]
    if repo in EXCLUDE:
        continue
    merged = (item.get("pull_request") or {}).get("merged_at")
    state = "MERGED" if merged else item["state"].upper()
    counts[state] += 1
    repos.setdefault(repo, []).append((state, item["number"], item["title"].strip(), item["html_url"]))

owner_types = {}
for repo in repos:
    owner = repo.split("/")[0]
    if owner not in owner_types:
        try:
            owner_types[owner] = api(f"/users/{owner}").get("type", "User")
        except Exception:
            owner_types[owner] = "User"

state_order = {"MERGED": 0, "OPEN": 1, "CLOSED": 2}
state_label = {"MERGED": "🟣 merged", "OPEN": "🟢 open"}
rows = []
closed = []
for repo in sorted(repos, key=lambda r: (-len(repos[r]), r.lower())):
    owner = repo.split("/")[0]
    icon = ""
    if owner_types.get(owner) == "Organization":  # official org logo, not a personal avatar
        icon = f'<img src="https://github.com/{owner}.png?size=64" width="20" height="20" alt="" /> '
    project = f"{icon}**[{repo}](https://github.com/{repo})**"
    first = True
    for state, number, title, html_url in sorted(repos[repo], key=lambda x: (state_order[x[0]], -x[1])):
        if state == "CLOSED":
            closed.append(f"- [{repo}#{number}]({html_url}) {title}")
            continue
        rows.append(f"| {project if first else ''} | [#{number}]({html_url}) {title} | {state_label[state]} |")
        first = False

total = sum(len(v) for v in repos.values())
closed_block = ""
if closed:
    closed_block = (
        f"\n\n<details>\n<summary>Closed ({len(closed)})</summary>\n\n"
        + "\n".join(closed)
        + "\n\n</details>\n"
    )
summary = (
    f"{total} pull requests across {len(repos)} repositories · "
    f"{counts['MERGED']} merged · {counts['OPEN']} open · {counts['CLOSED']} closed\n\n"
    "| Project | Pull request | State |\n| :-- | :-- | :-- |\n"
    + "\n".join(rows)
    + closed_block
    + f"\n[See all on GitHub](https://github.com/search?q=author%3A{USER}+type%3Apr&type=pullrequests)\n"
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
