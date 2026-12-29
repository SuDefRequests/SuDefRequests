#!/usr/bin/env python3
"""Regenerate the Open Source sections of README.md.

Replaces the block between PRS:START / PRS:END with two boxes (Open and
Merged) of real Open Source contributions. Uses only the stdlib so the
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

# Only genuine Open Source: PRs authored by USER in someone else's repo.
OWNER = USER.lower()
EXCLUDE = {"Kunal1819/ric-backend"}  # not OSS

# Contributions GitHub's author: search misses, or items pinned deliberately.
# Ordered first in their respective boxes: KWin, then Claude-BugHunter in Merged.
EXTRA = [
    {
        "repo": "KDE/KWin",
        "icon": "https://cdn.simpleicons.org/kde/1D99F3",
        "project_url": "https://invent.kde.org/plasma/kwin",
        "state": "MERGED",
        "number": "!10564",
        "title": "plugins/overview: Guard against null desktop heap in selectNext",
        "url": "https://invent.kde.org/plasma/kwin/-/merge_requests/10564",
        "pin": 0,
    },
    {
        "repo": "elementalsouls/Claude-BugHunter",
        "state": "MERGED",
        "number": "#357",
        "title": "fix(mcp): wire --burp-url with --hackerone and drop stale V1 config",
        "url": "https://github.com/elementalsouls/Claude-BugHunter/pull/357",
        "pin": 1,
    },
    {
        "repo": "krisgfx9/Wireless-Device-Battery-Monitor",
        "state": "MERGED",
        "number": "#3959",
        "title": "feat(linux): enable Zebronics, Keychron, Ninjutso and Rapoo devices",
        "url": "https://github.com/krisgfx9/Wireless-Device-Battery-Monitor/pull/3959",
        "pin": None,
    },
    {
        "repo": "elementalsouls/Claude-BugHunter",
        "state": "LANDED",
        "number": "#204",
        "title": "fix(mcp): OpenCode V2 config shape and remote Burp endpoint support (landed in 819578a, co-authored)",
        "url": "https://github.com/elementalsouls/Claude-BugHunter/pull/204",
        "pin": None,
    },
]

# Private org repos: not listed until public, counted in the summary instead.
PRIVATE_ORG_REPOS = {"ZenYukti-Labs/zenisy"}
PRIVATE_MERGED_COUNT = 10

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


def add(repo, state, number, title, url, icon=None, project_url=None, pin=None):
    entry = repos.setdefault(repo, {"rows": [], "icon": icon, "url": project_url or f"https://github.com/{repo}"})
    if project_url:
        entry["url"] = project_url
    if icon:
        entry["icon"] = icon
    entry["rows"].append((state, number, title, url, pin))


for item in items:
    repo = item["repository_url"].split("/repos/")[-1]
    if repo in EXCLUDE or repo.split("/")[0].lower() == OWNER:
        continue  # skip own repos and non-OSS
    number = f"#{item['number']}"
    if any(e.get("number") == number and e["repo"] == repo for e in EXTRA):
        continue  # EXTRA entry overrides the search result (pin / landed status)
    merged = (item.get("pull_request") or {}).get("merged_at")
    state = "MERGED" if merged else item["state"].upper()
    if state == "CLOSED" or repo in PRIVATE_ORG_REPOS:
        continue
    add(repo, state, f"#{item['number']}", item["title"].strip(), item["html_url"])

for e in EXTRA:
    add(e["repo"], e["state"], e["number"], e["title"], e["url"],
        icon=e.get("icon"), project_url=e.get("project_url"), pin=e.get("pin"))

owner_types = {}
for repo, entry in repos.items():
    if entry["icon"]:
        continue
    owner = repo.split("/")[0]
    if owner not in owner_types:
        try:
            owner_types[owner] = api(f"/users/{owner}").get("type", "User")
        except Exception:
            owner_types[owner] = "User"
    if owner_types[owner] == "Organization":  # official org logo, not a personal avatar
        entry["icon"] = f"https://github.com/{owner}.png?size=64"


def table(rows_by_repo):
    out = [
        "<table>",
        "<thead><tr><th>Project</th><th>Contribution</th></tr></thead>",
        "<tbody>",
    ]
    for repo, rows in rows_by_repo:
        icon = repos[repo]["icon"]
        img = f'<img src="{icon}" width="28" height="28" alt="" /> ' if icon else ""
        project = f"{img}<a href='{repos[repo]['url']}'><b>{repo}</b></a>"
        for i, (state, number, title, url, pin) in enumerate(rows):
            label = f'<a href="{url}">{number}</a> {title}'
            out.append(f"<tr><td>{project if i == 0 else ''}</td><td>{label}</td></tr>")
    out += ["</tbody>", "</table>"]
    return "\n".join(out)


merged, landed, opened = [], [], []
grouped = {}
for repo in repos:
    rows = repos[repo]["rows"]
    for state in ("MERGED", "LANDED", "OPEN"):
        sub = [r for r in rows if r[0] == state]
        if sub:
            grouped.setdefault(state, []).append((repo, sorted(sub, key=lambda x: (x[4] is None, -int(re.sub(r"\D", "", x[1]) or 0)))))

repo_order = sorted(repos, key=lambda r: (-len(repos[r]["rows"]), r.lower()))
for state, bucket in (("MERGED", merged), ("LANDED", landed), ("OPEN", opened)):
    numbered = [row for row in grouped.get(state, []) if any(r[4] is not None for r in row[1])]
    rest = [row for row in grouped.get(state, []) if not any(r[4] is not None for r in row[1])]
    rest.sort(key=lambda row: repo_order.index(row[0]))
    numbered.sort(key=lambda row: min(r[4] for r in row[1] if r[4] is not None))
    bucket.extend(numbered + rest)

merged_count = sum(len(v) for _, v in merged)
landed_count = sum(len(v) for _, v in landed)
open_count = sum(len(v) for _, v in opened)
total = merged_count + landed_count + open_count
extra_box = (
    "<details open>\n<summary>Landed via co-authored commit</summary>\n\n"
    + table(landed)
    + "\n\n</details>\n\n"
    if landed else ""
)
summary = (
    f"{total} open-source contributions · {merged_count} merged · "
    f"{landed_count} landed · {open_count} open\n"
    f"plus {PRIVATE_MERGED_COUNT} merged PRs in private organization repos\n\n"
    "<details open>\n<summary>Merged</summary>\n\n"
    + table(merged)
    + "\n\n</details>\n\n"
    + extra_box
    + "<details open>\n<summary>Open</summary>\n\n"
    + table(opened)
    + "\n\n</details>\n"
)

with open(README, encoding="utf-8") as f:
    content = f.read()

if START not in content or END not in content:
    raise SystemExit(f"README is missing the {START} / {END} markers")

new = re.sub(re.escape(START) + r".*?" + re.escape(END), START + "\n" + summary + END, content, flags=re.S)
if new != content:
    with open(README, "w", encoding="utf-8") as f:
        f.write(new)
    print(f"updated {README} with {total} open-source contributions")
else:
    print("no changes")
