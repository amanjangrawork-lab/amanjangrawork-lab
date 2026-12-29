import datetime
import html
import json
import os
import sys
import urllib.error
import urllib.request

USERNAME = os.environ.get("GITHUB_USERNAME", "amanjangrawork-lab")
TOKEN = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
OUT = os.environ.get("OUTPUT", "dist/stats.svg")

def graphql(query, variables):
    if not TOKEN:
        return None
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode("utf-8"),
        headers={
            "Authorization": f"bearer {TOKEN}",
            "Content-Type": "application/json",
            "User-Agent": "profile-stats-generator",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))

def fetch_from_github():
    if not TOKEN:
        return None
    q = """
    query($login:String!, $from:DateTime!, $to:DateTime!) {
      user(login:$login) {
        createdAt
        contributionsCollection(from:$from, to:$to) {
          contributionCalendar {
            totalContributions
            weeks {
              contributionDays {
                date
                contributionCount
              }
            }
          }
        }
      }
    }
    """
    # get created year
    now = datetime.datetime.now(datetime.timezone.utc)
    # probe current year for createdAt
    data = graphql(q, {"login": USERNAME, "from": f"{now.year}-01-01T00:00:00Z", "to": f"{now.year}-12-31T23:59:59Z"})
    if not data or "errors" in data or not data.get("data", {}).get("user"):
        return None
    created_at = data["data"]["user"]["createdAt"]
    start_year = int(created_at[:4])
    years = {}
    all_days = {}
    for year in range(start_year, now.year + 1):
        d = graphql(q, {"login": USERNAME, "from": f"{year}-01-01T00:00:00Z", "to": f"{year}-12-31T23:59:59Z"})
        if not d or "errors" in d or not d.get("data", {}).get("user"):
            continue
        cal = d["data"]["user"]["contributionsCollection"]["contributionCalendar"]
        years[year] = cal["totalContributions"]
        for w in cal["weeks"]:
            for day in w["contributionDays"]:
                all_days[day["date"]] = day["contributionCount"]
    return {"years": years, "days": all_days}

def fetch_from_public():
    url = f"https://github-contributions-api.jogruber.de/v4/{USERNAME}?y=all"
    req = urllib.request.Request(url, headers={"User-Agent": "profile-stats-generator"})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.loads(r.read().decode("utf-8"))
    totals = data.get("total", {})
    years = {int(k): int(v) for k, v in totals.items()}
    days = {}
    contribs = data.get("contributions", [])
    if isinstance(contribs, list):
        for day in contribs:
            days[day["date"]] = int(day.get("count", 0))
    elif isinstance(contribs, dict):
        for _, arr in contribs.items():
            for day in arr:
                days[day["date"]] = int(day.get("count", 0))
    # If y=all didn't return daily contributions (some APIs don't), fetch per year
    if not days and years:
        for year in years:
            url = f"https://github-contributions-api.jogruber.de/v4/{USERNAME}?y={year}"
            req = urllib.request.Request(url, headers={"User-Agent": "profile-stats-generator"})
            with urllib.request.urlopen(req, timeout=30) as r:
                d = json.loads(r.read().decode("utf-8"))
            for day in d.get("contributions", []):
                days[day["date"]] = int(day.get("count", 0))
    return {"years": years, "days": days}

def compute_streaks(days):
    # days: dict date->count
    if not days:
        return 0, 0
    today = datetime.datetime.now(datetime.timezone.utc).date()
    # use UTC today; also consider that contributions may appear as today in local tz.
    # Compute current streak ending today or yesterday.
    def streak_from(start):
        s = 0
        x = start
        while True:
            k = x.isoformat()
            if days.get(k, 0) > 0:
                s += 1
                x -= datetime.timedelta(days=1)
            else:
                break
        return s
    current = max(streak_from(today), streak_from(today - datetime.timedelta(days=1)))
    # longest
    longest = 0
    run = 0
    # iterate over full range
    all_dates = sorted(days.keys())
    if all_dates:
        start = datetime.date.fromisoformat(all_dates[0])
        end = max(datetime.date.fromisoformat(all_dates[-1]), today)
        x = start
        while x <= end:
            if days.get(x.isoformat(), 0) > 0:
                run += 1
                if run > longest:
                    longest = run
            else:
                run = 0
            x += datetime.timedelta(days=1)
    return current, longest

def make_svg(years, current, longest):
    years_sorted = sorted(years.items())
    total_all = sum(v for _, v in years_sorted)
    # Use a daily date (not a minute-level timestamp) so the SVG hash only changes
    # when contribution data actually changes, avoiding unnecessary cache-bust commits.
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
    safe_username = html.escape(USERNAME, quote=True)

    # layout
    width = 800
    pad = 28
    row_h = 34
    header_h = 70
    year_block_h = max(60, len(years_sorted) * row_h + 40)
    stats_block_y = pad + header_h + year_block_h + 20
    height = stats_block_y + 110

    # year bars
    max_val = max([v for _, v in years_sorted] + [1])
    bar_x = 260
    bar_max_w = width - bar_x - pad - 70
    year_rows = []
    for i, (year, val) in enumerate(years_sorted):
        y = pad + header_h + 40 + i * row_h
        w = int((val / max_val) * bar_max_w) if max_val else 0
        if val > 0 and w < 4:
            w = 4
        year_rows.append(f'''
  <text x="{pad}" y="{y}" class="label">{year} (Jan 1 - Dec 31)</text>
  <rect x="{bar_x}" y="{y-14}" rx="6" ry="6" width="{bar_max_w}" height="18" fill="#21262d"/>
  <rect x="{bar_x}" y="{y-14}" rx="6" ry="6" width="{w}" height="18" fill="#58A6FF"/>
  <text x="{bar_x + bar_max_w + 10}" y="{y}" class="value">{val}</text>''')

    # streak boxes
    box_w = 220
    box_h = 74
    gap = 20
    boxes_x = pad
    def box(x, y, title, val, sub):
        return f'''
  <rect x="{x}" y="{y}" rx="12" ry="12" width="{box_w}" height="{box_h}" fill="#161b22" stroke="#30363d"/>
  <text x="{x+16}" y="{y+28}" class="box-title">{title}</text>
  <text x="{x+16}" y="{y+56}" class="box-value">{val}</text>
  <text x="{x+90}" y="{y+56}" class="box-sub">{sub}</text>'''

    streak_boxes = box(boxes_x, stats_block_y, "Current Streak", current, "days")
    streak_boxes += box(boxes_x + box_w + gap, stats_block_y, "Longest Streak", longest, "days")
    streak_boxes += box(boxes_x + (box_w + gap) * 2, stats_block_y, "Total (all years)", total_all, "contributions")

    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="GitHub stats for {safe_username}">
  <defs>
    <style>
      .bg {{ fill: #0d1117; }}
      .title {{ font: 700 22px 'Segoe UI', Ubuntu, Arial, sans-serif; fill: #e6edf3; }}
      .sub {{ font: 400 13px 'Segoe UI', Ubuntu, Arial, sans-serif; fill: #8b949e; }}
      .section {{ font: 600 15px 'Segoe UI', Ubuntu, Arial, sans-serif; fill: #e6edf3; }}
      .label {{ font: 400 14px 'Segoe UI', Ubuntu, Arial, sans-serif; fill: #c9d1d9; }}
      .value {{ font: 600 14px 'Segoe UI', Ubuntu, Arial, sans-serif; fill: #58A6FF; }}
      .box-title {{ font: 500 13px 'Segoe UI', Ubuntu, Arial, sans-serif; fill: #8b949e; }}
      .box-value {{ font: 700 28px 'Segoe UI', Ubuntu, Arial, sans-serif; fill: #58A6FF; }}
      .box-sub {{ font: 400 13px 'Segoe UI', Ubuntu, Arial, sans-serif; fill: #8b949e; }}
    </style>
  </defs>
  <rect x="0" y="0" width="{width}" height="{height}" rx="16" class="bg"/>
  <rect x="0.5" y="0.5" width="{width-1}" height="{height-1}" rx="16" fill="none" stroke="#30363d"/>

  <text x="{pad}" y="{pad+28}" class="title">GitHub Stats</text>
  <text x="{pad}" y="{pad+50}" class="sub">@{safe_username} · auto-updated · {now}</text>

  <text x="{pad}" y="{pad+header_h+10}" class="section">Total contributions per year</text>
  {''.join(year_rows)}

  <text x="{pad}" y="{stats_block_y-10}" class="section">Streaks</text>
  {streak_boxes}
</svg>'''
    return svg

def main():
    data = None
    try:
        data = fetch_from_github()
    except Exception as e:
        print(f"GitHub API fetch failed: {e}", file=sys.stderr)
    if not data or not data.get("days"):
        print("GitHub API unavailable; falling back to public contributions API", file=sys.stderr)
        try:
            data = fetch_from_public()
        except Exception as e:
            print(f"Public API fetch failed: {e}", file=sys.stderr)
            sys.exit(1)
    years = data.get("years", {})
    days = data.get("days", {})
    current, longest = compute_streaks(days)
    svg = make_svg(years, current, longest)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(svg)
    print(f"Generated {OUT}")
    print(f"Years: {years}")
    print(f"Current streak: {current}, Longest streak: {longest}")

if __name__ == "__main__":
    main()
