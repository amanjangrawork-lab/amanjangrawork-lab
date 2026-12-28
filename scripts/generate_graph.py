import datetime
import json
import os
import sys
import urllib.request

USERNAME = os.environ.get("GITHUB_USERNAME", "amanjangrawork-lab")
TOKEN = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
OUT = os.environ.get("GRAPH_OUTPUT", "dist/contribution-graph.svg")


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


def fetch_days():
    q = """
    query($login:String!, $from:DateTime!, $to:DateTime!) {
      user(login:$login) {
        contributionsCollection(from:$from, to:$to) {
          contributionCalendar {
            weeks { contributionDays { date contributionCount } }
          }
        }
      }
    }
    """
    now = datetime.datetime.now(datetime.timezone.utc)
    start = now - datetime.timedelta(days=365)
    try:
        data = graphql(q, {"login": USERNAME, "from": start.strftime("%Y-%m-%dT00:00:00Z"), "to": now.strftime("%Y-%m-%dT23:59:59Z")})
        if data and not data.get("errors") and data.get("data", {}).get("user"):
            days = {}
            for w in data["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]:
                for d in w["contributionDays"]:
                    days[d["date"]] = d["contributionCount"]
            if days:
                return days
    except Exception as e:
        print(f"GitHub GraphQL fetch failed: {e}", file=sys.stderr)

    # Fallback: public contributions API
    url = f"https://github-contributions-api.jogruber.de/v4/{USERNAME}?y=all"
    req = urllib.request.Request(url, headers={"User-Agent": "profile-stats-generator"})
    with urllib.request.urlopen(req, timeout=30) as r:
        payload = json.loads(r.read().decode("utf-8"))
    days = {}
    contribs = payload.get("contributions", [])
    if isinstance(contribs, list):
        for d in contribs:
            days[d["date"]] = int(d.get("count", 0))
    elif isinstance(contribs, dict):
        for arr in contribs.values():
            for d in arr:
                days[d["date"]] = int(d.get("count", 0))
    return days


def make_graph(days):
    today = datetime.datetime.now(datetime.timezone.utc).date()
    end = today + datetime.timedelta(days=(5 - today.weekday()) % 7)
    start = end - datetime.timedelta(days=52 * 7 + 6)
    cell, gap, step = 12, 3, 15
    pad_x, pad_y = 34, 42
    width = pad_x + 53 * step + 12
    height = pad_y + 7 * step + 20
    colors = ["#161b22", "#0e4429", "#006d32", "#26a641", "#39d353"]
    rects, month_labels = [], []
    last_month = None
    for w in range(53):
        x = pad_x + w * step
        week_start = start + datetime.timedelta(days=w * 7)
        if week_start.month != last_month:
            last_month = week_start.month
            month_labels.append(f'<text x="{x}" y="{pad_y - 10}" class="mon">{week_start.strftime("%b")}</text>')
        for row in range(7):
            day = week_start + datetime.timedelta(days=row)
            k = day.isoformat()
            if day > today:
                continue
            count = days.get(k, 0)
            level = 0 if count == 0 else 1 if count <= 2 else 2 if count <= 5 else 3 if count <= 9 else 4
            y = pad_y + row * step
            rects.append(
                f'<rect x="{x}" y="{y}" width="{cell}" height="{cell}" rx="2" fill="{colors[level]}">'
                f"<title>{k}: {count} contribution{'s' if count != 1 else ''}</title></rect>"
            )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label="GitHub contribution graph for {USERNAME}">'
        "<defs><style>.mon { font: 400 11px 'Segoe UI', Ubuntu, Arial, sans-serif; fill: #8b949e; }</style></defs>"
        f'<rect x="0" y="0" width="{width}" height="{height}" rx="14" fill="#0d1117"/>'
        + "".join(month_labels)
        + "".join(rects)
        + "</svg>"
    )


if __name__ == "__main__":
    days = fetch_days()
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(make_graph(days))
    print(f"Generated {OUT} with {len(days)} days")
