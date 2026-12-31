"""Create two days of test Parquet (stars 100->105, forks 10->12)."""
from datetime import datetime, timezone
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

import transform

OUT = Path("data/test/curated/github")


def row(repo_id, name, stars, forks, day):
    at = datetime(2026, 12, day, tzinfo=timezone.utc)
    return {"repo_id": repo_id, "repo_name": name, "stars": stars,
            "forks": forks, "pushed_at": at, "collected_at": at}


DAYS = {
    1: [row(1, "example/test-repo", 100, 10, 1)],
    2: [row(1, "example/test-repo", 105, 12, 2),
        row(2, "example/new-repo", 50, 5, 2)],  # one day only -> no diff
}


def write(root: Path = OUT) -> None:
    for day, rows in DAYS.items():
        path = root / f"snapshot_date=2026-12-{day:02d}" / "metrics.parquet"
        path.parent.mkdir(parents=True, exist_ok=True)
        pq.write_table(pa.Table.from_pylist(rows, schema=transform.SCHEMA), path)
        print(path)


if __name__ == "__main__":
    write()
