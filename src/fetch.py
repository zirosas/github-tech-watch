import json, os, urllib.request
from datetime import datetime, timezone
from pathlib import Path

def fetch_repo(full_name: str) -> dict:
    req = urllib.request.Request(
        f"https://api.github.com/repos/{full_name}",
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}",
            "X-GitHub-Api-Version": "2026-03-10",
            "User-Agent": "github-tech-watch",
        },
    )
    with urllib.request.urlopen(req, timeout=10) as res:
        return json.load(res)

if __name__ == "__main__":
    now = datetime.now(timezone.utc)
    out = Path(f"data/raw/dt={now:%Y-%m-%d}")
    out.mkdir(parents=True, exist_ok=True)
    for name in json.loads(Path("repos.json").read_text()):
        record = {"collected_at": now.isoformat(), "repo": fetch_repo(name)}
        path = out / f"{name.replace('/', '__')}.json"
        path.write_text(json.dumps(record))
        print(name, record["repo"]["stargazers_count"])