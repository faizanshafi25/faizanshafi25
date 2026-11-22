#!/usr/bin/env python3
"""Generate two GitHub cards: assets/stats.svg (contributions, commits,
pull requests, repositories) and assets/streak.svg (current and longest streak).

Uses only the Python standard library and the GitHub GraphQL API.
If anything fails, the script exits with an error and leaves the
existing card untouched.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import sys
import time
import urllib.error
import urllib.request
from xml.sax.saxutils import escape

USER = os.environ.get("GH_USER", "faizanshafi25")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
OUT_STATS = os.environ.get("OUT_STATS", "assets/stats.svg")
OUT_STREAK = os.environ.get("OUT_STREAK", "assets/streak.svg")

QUERY = """
query($login: String!) {
  user(login: $login) {
    repositories(ownerAffiliations: OWNER, privacy: PUBLIC) { totalCount }
    contributionsCollection {
      totalCommitContributions
      totalPullRequestContributions
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
    }
  }
}
"""

# ---------------------------------------------------------------- data


def compute_streaks(days):
    """days: iterable of (iso_date, count).

    Returns (current, longest, longest_start, longest_end, current_start).
    A day with no contribution yet today does not break the current streak.
    """
    days = sorted(days)
    longest = run = 0
    run_start = None
    best = (None, None)
    for date, count in days:
        if count > 0:
            if run == 0:
                run_start = date
            run += 1
            if run > longest:
                longest, best = run, (run_start, date)
        else:
            run = 0

    current = 0
    i = len(days) - 1
    if i >= 0 and days[i][1] == 0:
        i -= 1
    current_start = None
    while i >= 0 and days[i][1] > 0:
        current += 1
        current_start = days[i][0]
        i -= 1
    return current, longest, best[0], best[1], current_start


def request_json(payload, attempts=3):
    last = None
    for n in range(attempts):
        try:
            req = urllib.request.Request(
                "https://api.github.com/graphql",
                data=json.dumps(payload).encode(),
                headers={
                    "Authorization": f"bearer {TOKEN}",
                    "Content-Type": "application/json",
                    "User-Agent": "profile-stats-card",
                },
            )
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.load(resp)
        except (urllib.error.URLError, TimeoutError) as exc:
            last = exc
            time.sleep(2 * (n + 1))
    raise SystemExit(f"Could not reach the GitHub API: {last}")


def fetch_stats():
    if not TOKEN:
        raise SystemExit("GITHUB_TOKEN is not set.")
    data = request_json({"query": QUERY, "variables": {"login": USER}})
    user = (data.get("data") or {}).get("user")
    if "errors" in data or not user:
        raise SystemExit(f"GitHub API error: {data.get('errors', data)}")

    coll = user["contributionsCollection"]
    cal = coll["contributionCalendar"]
    today = dt.datetime.now(dt.timezone.utc).date().isoformat()
    days = [
        (d["date"], d["contributionCount"])
        for week in cal["weeks"]
        for d in week["contributionDays"]
        if d["date"] <= today
    ]
    current, longest, start, end, cur_start = compute_streaks(days)
    return {
        "contributions": cal["totalContributions"],
        "commits": coll["totalCommitContributions"],
        "pull_requests": coll["totalPullRequestContributions"],
        "repos": user["repositories"]["totalCount"],
        "current": current,
        "longest": longest,
        "longest_range": (start, end),
        "current_start": cur_start,
    }


def demo_stats(kind):
    """Local previews only: MOCK=demo or MOCK=blank."""
    if kind == "blank":
        return {k: "-" for k in
                ("contributions", "commits", "pull_requests", "repos", "current", "longest")} | {
                    "longest_range": (None, None), "current_start": None}
    base = dt.date(2026, 11, 2)
    counts = [3, 1, 0, 2, 5, 4, 1, 0, 0, 2, 1, 1, 6, 2]
    days = [((base - dt.timedelta(days=len(counts) - 1 - i)).isoformat(), n)
            for i, n in enumerate(counts)]
    current, longest, start, end, cur_start = compute_streaks(days)
    return {"contributions": 45, "commits": 31, "pull_requests": 2, "repos": 3,
            "current": current, "longest": longest, "longest_range": (start, end),
            "current_start": cur_start}

# ------------------------------------------------------------- rendering

SANS = "'Segoe UI', -apple-system, BlinkMacSystemFont, 'Helvetica Neue', Arial, sans-serif"
BG, BORDER, TILE = "#0B1120", "#123B55", "#0E2A40"
CYAN, TEXT, MUTED, DIM = "#38BDF8", "#E2F3FF", "#94A3B8", "#64748B"


def short_date(iso):
    d = dt.date.fromisoformat(iso)
    return f"{d.strftime('%b')} {d.day}"


def days_label(n):
    if n == "-":
        return "-"
    return f"{n} day" if n == 1 else f"{n} days"


def tile(x, y, w, label, value, note=""):
    note_svg = (
        f'<text x="{x + 18}" y="{y + 77}" font-family="{SANS}" font-size="12" fill="{DIM}">{escape(note)}</text>'
        if note else ""
    )
    return (
        f'  <rect x="{x}" y="{y}" width="{w}" height="88" rx="12" fill="{TILE}" fill-opacity="0.6" stroke="{BORDER}"/>\n'
        f'  <text x="{x + 18}" y="{y + 28}" font-family="{SANS}" font-size="14" fill="{MUTED}">{escape(label)}</text>\n'
        f'  <text x="{x + 18}" y="{y + 58}" font-family="{SANS}" font-size="32" font-weight="700" fill="{CYAN}">{escape(str(value))}</text>\n'
        f'  {note_svg}\n'
    )


def frame(title, aria, tiles, footer):
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 640 210" role="img" aria-label="{escape(aria)}">
  <defs>
    <linearGradient id="bar" x1="0" x2="1"><stop offset="0" stop-color="#0E7490"/><stop offset="1" stop-color="{CYAN}"/></linearGradient>
    <clipPath id="c"><rect x="1.5" y="1.5" width="637" height="207" rx="16"/></clipPath>
  </defs>
  <rect x="1.5" y="1.5" width="637" height="207" rx="16" fill="{BG}" stroke="{BORDER}" stroke-width="2"/>
  <g clip-path="url(#c)"><rect x="0" y="0" width="640" height="6" fill="url(#bar)"/></g>
  <text x="40" y="50" font-family="{SANS}" font-size="22" font-weight="700" fill="{TEXT}">{escape(title)}</text>
  <text x="600" y="50" text-anchor="end" font-family="{SANS}" font-size="14" fill="{MUTED}">@{escape(USER)} · last 12 months</text>
{tiles}  <text x="40" y="190" font-family="{SANS}" font-size="12" fill="{DIM}">{escape(footer)}</text>
</svg>
'''


def render_stats(s):
    labels = [("Contributions", s["contributions"]), ("Commits", s["commits"]),
              ("Pull requests", s["pull_requests"]), ("Repositories", s["repos"])]
    tiles = "".join(tile(40 + i * 143, 78, 131, label, value) for i, (label, value) in enumerate(labels))
    return frame("GitHub activity", f"GitHub activity for {USER}", tiles,
                 "Source: GitHub contribution data. Updated daily.")


def render_streak(s):
    start, end = s["longest_range"]
    if start and end:
        longest_note = short_date(start) if start == end else f"{short_date(start)} - {short_date(end)}"
    else:
        longest_note = ""
    current_note = f"Since {short_date(s['current_start'])}" if s.get("current_start") else ""
    tiles = (tile(40, 78, 274, "Current streak", days_label(s["current"]), current_note)
             + tile(326, 78, 274, "Longest streak", days_label(s["longest"]), longest_note))
    return frame("Contribution streak", f"GitHub contribution streaks for {USER}", tiles,
                 "A day with no activity yet today does not break the current streak.")

# ------------------------------------------------------------------ main


def main():
    mock = os.environ.get("MOCK")
    stats = demo_stats(mock) if mock else fetch_stats()
    for path, svg in ((OUT_STATS, render_stats(stats)), (OUT_STREAK, render_streak(stats))):
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(svg)
        print("Wrote", path)
    print(stats)


if __name__ == "__main__":
    sys.exit(main())
