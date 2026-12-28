"""Collect GitHub repository metadata into one daily snapshot."""
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

API_URL = "https://api.github.com/repos/{}"
TIMEOUT = (5, 10)  # connect, read (seconds)
MAX_ATTEMPTS = 3
MAX_TOTAL_WAIT = 60  # total seconds one run may spend sleeping
RAW_ROOT = Path("data/raw/github")


class FetchError(Exception):
    pass


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def rate_limit_wait(res, attempt: int) -> float | None:
    """Seconds to wait if the response is a rate limit, otherwise None."""
    if res.status_code not in (403, 429):
        return None
    retry_after = res.headers.get("retry-after")
    if retry_after:
        return float(retry_after)
    if res.headers.get("x-ratelimit-remaining") == "0":
        reset = float(res.headers.get("x-ratelimit-reset", 0))
        return max(reset - time.time(), 0) + 1
    if res.status_code == 429 or "rate limit" in res.text.lower():
        return 60 * 2 ** (attempt - 1)  # secondary limit without headers
    return None  # an ordinary 403


class GitHubClient:
    def __init__(self, session=None, token=None, sleep=time.sleep,
                 max_total_wait=MAX_TOTAL_WAIT):
        self.session = session or requests.Session()
        self.sleep = sleep
        self.wait_left = max_total_wait
        self.headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2026-03-10",
            "User-Agent": "github-tech-watch",
        }
        if token:  # without a token the request is unauthenticated
            self.headers["Authorization"] = f"Bearer {token}"

    def get_repo(self, name: str) -> dict:
        for attempt in range(1, MAX_ATTEMPTS + 1):
            try:
                res = self.session.get(
                    API_URL.format(name), headers=self.headers, timeout=TIMEOUT
                )
            except (requests.Timeout, requests.ConnectionError) as e:
                reason, wait = type(e).__name__, 2 ** (attempt - 1)
            else:
                if res.status_code == 200:
                    return res.json()
                reason = f"HTTP {res.status_code}"
                wait = rate_limit_wait(res, attempt)
                if wait is None:
                    if res.status_code < 500:  # 404, 401 etc: do not retry
                        raise FetchError(f"{name}: {reason}")
                    wait = 2 ** (attempt - 1)

            if attempt == MAX_ATTEMPTS:
                break
            if wait > self.wait_left:
                raise FetchError(
                    f"{name}: {reason}, needs {wait:.0f}s wait "
                    f"(only {self.wait_left:.0f}s left)"
                )
            self.wait_left -= wait
            self.sleep(wait)
        raise FetchError(f"{name}: {reason} after {MAX_ATTEMPTS} attempts")


def collect(names: list[str], client: GitHubClient) -> dict:
    """All repositories or nothing: any failure raises FetchError."""
    if not names:
        raise FetchError("no repositories configured")
    started = utc_now()
    repos = []
    for name in names:
        body = client.get_repo(name)
        repos.append(
            {"name": name, "fetched_at": utc_now().isoformat(), "response": body}
        )
    return {"collected_at": started.isoformat(), "repositories": repos}


def snapshot_path(root: Path, date: str) -> Path:
    return root / f"snapshot_date={date}" / "snapshot.json"


def save(snapshot: dict, root: Path) -> Path:
    date = snapshot["collected_at"][:10]
    path = snapshot_path(root, date)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(snapshot, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)  # atomic: no half-written snapshot
    return path


def main() -> int:
    existing = snapshot_path(RAW_ROOT, f"{utc_now():%Y-%m-%d}")
    if existing.exists():  # same-day rerun reuses Raw
        print(existing)
        return 0
    names = json.loads(Path("repos.json").read_text(encoding="utf-8"))
    client = GitHubClient(token=os.environ.get("GITHUB_TOKEN"))
    try:
        snapshot = collect(names, client)
    except FetchError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1
    print(save(snapshot, RAW_ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
