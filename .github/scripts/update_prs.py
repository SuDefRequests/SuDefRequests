#!/usr/bin/env python3
"""Regenerate the Open Source contribution tables in README.md.

Replaces the block between PRS:START / PRS:END with three boxes (Merged,
Landed via co-authored commit, Open) of real Open Source contributions.
Uses only the Python standard library so the workflow needs no pip install.
"""
import html
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

USER = os.environ.get("GITHUB_USER", "SuDefRequests")
TOKEN = os.environ.get("GITHUB_TOKEN", "").strip()
README = os.environ.get("README_PATH", "README.md")
START = "<!-- PRS:START -->"
END = "<!-- PRS:END -->"

# Only genuine Open Source: PRs authored by USER in someone else's repo.
OWNER = USER.lower()
EXCLUDE = {"kunal1819/ric-backend"}  # not OSS

# Contributions GitHub's author: search misses, or items pinned deliberately.
# Pinned entries appear first in their respective boxes: KWin, then Claude-BugHunter.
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
PRIVATE_ORG_REPOS = {"zenyukti-labs/zenisy"}
PRIVATE_MERGED_COUNT = 10

if not TOKEN:
    print("GITHUB_TOKEN is not set - skipping (add a PROFILE_TOKEN secret to enable).")
    raise SystemExit(0)


def esc(value):
    """Escape API-provided text before inserting it into HTML."""
    return html.escape(str(value or ""), quote=True)


def api(path):
    req = urllib.request.Request(
        f"https://api.github.com{path}",
        headers={
            "Authorization": f"Bearer {TOKEN}",
            "Accept": "application/vnd.github+json",
            "User-Agent": f"{USER}-profile-readme",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as res:
            return json.load(res), res.headers
    except urllib.error.HTTPError as exc:
        if exc.code in (403, 429) and int(exc.headers.get("X-RateLimit-Remaining", "1")) == 0:
            raise SystemExit("GitHub API rate limit reached - leaving README unchanged") from exc
        raise SystemExit(f"GitHub API error {exc.code} on {path} - leaving README unchanged") from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise SystemExit(f"GitHub API unreachable ({exc}) - leaving README unchanged") from exc


def search_prs():
    """Fetch all matching PRs across pages (GitHub search caps at 1000)."""
    query = urllib.parse.quote(f"author:{USER} type:pr")
    items = []
    for page in range(1, 11):
        batch, headers = api(f"/search/issues?q={query}&per_page=100&page={page}")
        items.extend(batch.get("items", []))
        link = headers.get("Link", "")
        if 'rel="next"' not in link or len(batch.get("items", [])) < 100:
            break
    return items


def num_key(number):
    digits = re.sub(r"\D", "", str(number))
    return -int(digits) if digits else 0


def validated_readme():
    with open(README, encoding="utf-8") as f:
        content = f.read()
    if content.count(START) != 1 or content.count(END) != 1:
        raise SystemExit(f"README must contain exactly one {START} and one {END}")
    if content.index(START) > content.index(END):
        raise SystemExit(f"{START} must appear before {END}")
    return content


# --- Collect (EXTRA has priority and dedupes against search results) ---------
repos = {}


def add(repo, state, number, title, url, icon=None, project_url=None, pin=None):
    key = repo.lower()
    entry = repos.setdefault(key, {
        "repo": repo,
        "rows": [],
        "icon": icon,
        "url": project_url or f"https://github.com/{repo}",
        "seen": set(),
    })
    if project_url:
        entry["url"] = project_url
    if icon:
        entry["icon"] = icon
    ident = number.lower()
    if (state, ident) in entry["seen"]:
        return
    entry["seen"].add((state, ident))
    entry["rows"].append((state, number, title, url, pin))


for e in EXTRA:
    add(e["repo"], e["state"], e["number"], e["title"], e["url"],
        icon=e.get("icon"), project_url=e.get("project_url"), pin=e.get("pin"))

extra_identifiers = {(e["repo"].lower(), e["number"].lower()) for e in EXTRA}

for item in search_prs():
    repo = item["repository_url"].split("/repos/")[-1]
    if repo.lower() in EXCLUDE or repo.split("/")[0].lower() == OWNER:
        continue  # skip own repos and non-OSS
    if repo.lower() in PRIVATE_ORG_REPOS:
        continue  # never expose private org repositories
    number = f"#{item['number']}"
    if (repo.lower(), number.lower()) in extra_identifiers:
        continue  # EXTRA entry overrides the search result (pin / landed status)
    merged = (item.get("pull_request") or {}).get("merged_at")
    state = "MERGED" if merged else item["state"].upper()
    if state == "CLOSED":
        continue
    add(repo, state, number, (item.get("title") or "").strip(), item["html_url"])

# Official org logo only for GitHub Organizations (not personal avatars).
owner_types = {}
for entry in repos.values():
    if entry["icon"]:
        continue
    owner = entry["repo"].split("/")[0]
    if owner not in owner_types:
        try:
            owner_types[owner], _ = api(f"/users/{owner}")
            owner_types[owner] = owner_types[owner].get("type", "User")
        except SystemExit:
            owner_types[owner] = "User"
    if owner_types[owner] == "Organization":
        entry["icon"] = f"https://github.com/{owner}.png?size=64"


def table(rows_by_repo):
    out = [
        "<table>",
        '<thead><tr><th align="left">Project</th><th align="left">Contribution</th></tr></thead>',
        "<tbody>",
    ]
    for key, rows in rows_by_repo:
        entry = repos[key]
        icon = entry["icon"]
        img = f'<img src="{esc(icon)}" width="28" height="28" alt="" /> ' if icon else ""
        project = f"{img}<a href='{esc(entry['url'])}'><b>{esc(entry['repo'])}</b></a>"
        for i, (state, number, title, url, pin) in enumerate(rows):
            label = f'<a href="{esc(url)}">{esc(number)}</a> {esc(title)}'
            out.append(f'<tr><td valign="top">{project if i == 0 else ""}</td><td valign="top">{label}</td></tr>')
    out += ["</tbody>", "</table>"]
    return "\n".join(out)


# --- Stable ordering: pinned rows first, then by PR count / repo name -------
grouped = {}
repo_order = sorted(repos, key=lambda k: (-len(repos[k]["rows"]), repos[k]["repo"].lower()))
for state in ("MERGED", "LANDED", "OPEN"):
    for key in repo_order:
        rows = sorted((r for r in repos[key]["rows"] if r[0] == state), key=lambda x: num_key(x[1]))
        if rows:
            grouped.setdefault(state, []).append((key, rows))


def order_bucket(state):
    numbered = [row for row in grouped.get(state, []) if any(r[4] is not None for r in row[1])]
    rest = [row for row in grouped.get(state, []) if not any(r[4] is not None for r in row[1])]
    numbered.sort(key=lambda row: min(r[4] for r in row[1] if r[4] is not None))
    rest.sort(key=lambda row: repo_order.index(row[0]))
    return numbered + rest


merged, landed, opened = order_bucket("MERGED"), order_bucket("LANDED"), order_bucket("OPEN")
merged_count = sum(len(v) for _, v in merged)
landed_count = sum(len(v) for _, v in landed)
open_count = sum(len(v) for _, v in opened)
total = merged_count + landed_count + open_count

parts = [
    f"{total} open-source contributions · {merged_count} merged · "
    f"{landed_count} landed · {open_count} open",
    f"plus {PRIVATE_MERGED_COUNT} merged PRs in private organization repos",
    "",
    "<details open>",
    "<summary>Merged</summary>",
    "",
    table(merged),
    "",
    "</details>",
]
if landed:
    parts += ["", "<details>", "<summary>Landed via co-authored commit</summary>", "", table(landed), "", "</details>"]
parts += ["", "<details>", "<summary>Open</summary>", "", table(opened), "", "</details>"]
summary = "\n".join(parts) + "\n"

content = validated_readme()
new = re.sub(re.escape(START) + r".*?" + re.escape(END), START + "\n" + summary + END, content, flags=re.S)
if new != content:
    with open(README, "w", encoding="utf-8") as f:
        f.write(new)
    print(f"updated {README} with {total} open-source contributions")
else:
    print("no changes")
