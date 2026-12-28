import hashlib
import os
import subprocess
import sys

README = "README.md"
BASE = "https://cdn.jsdelivr.net/gh/amanjangrawork-lab/amanjangrawork-lab@output/"
ASSETS = {
    "stats.svg": "dist/stats.svg",
    "contribution-graph.svg": "dist/contribution-graph.svg",
    "github-snake-dark.svg": "dist/github-snake-dark.svg",
    "github-snake.svg": "dist/github-snake.svg",
}

with open(README, "r", encoding="utf-8") as f:
    original = f.read()
content = original

for name, path in ASSETS.items():
    if not os.path.isfile(path):
        continue
    with open(path, "rb") as f:
        version = hashlib.sha256(f.read()).hexdigest()[:10]
    url = BASE + name
    # replace existing URL or URL with ?v=... param
    pattern = re_escape = url.replace(".", r"\.") + r"(\?v=[a-f0-9]+)?"
    import re
    content = re.sub(pattern, url + "?v=" + version, content)

if content != original:
    with open(README, "w", encoding="utf-8") as f:
        f.write(content)
    subprocess.run(["git", "config", "user.name", "github-actions[bot]"], check=True)
    subprocess.run(["git", "config", "user.email", "41898282+github-actions[bot]@users.noreply.github.com"], check=True)
    subprocess.run(["git", "add", README], check=True)
    subprocess.run(["git", "commit", "-m", "chore: refresh asset cache versions"], check=True)
    subprocess.run(["git", "push", "origin", "HEAD:main"], check=True)
    print("Updated cache-busting versions in README")
else:
    print("No cache version changes")

