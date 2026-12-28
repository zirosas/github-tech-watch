"""Convert a saved raw snapshot into typed Parquet. No API access."""
import json
import sys
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

RAW_ROOT = Path("data/raw/github")
CURATED_ROOT = Path("data/curated/github")

# API field -> column name
COLUMNS = {
    "id": "repo_id", "full_name": "repo_name", "stargazers_count": "stars",
    "forks_count": "forks", "pushed_at": "pushed_at",
}
REQUIRED = list(COLUMNS)
COUNT_COLUMNS = ["stargazers_count", "forks_count"]

TIMESTAMP = pa.timestamp("ms", tz="UTC")
SCHEMA = pa.schema([
    pa.field("repo_id", pa.int64(), nullable=False),
    pa.field("repo_name", pa.string(), nullable=False),
    pa.field("stars", pa.int64(), nullable=False),
    pa.field("forks", pa.int64(), nullable=False),
    pa.field("pushed_at", TIMESTAMP, nullable=False),
    pa.field("collected_at", TIMESTAMP, nullable=False),
])


class ValidationError(Exception):
    pass


def validate(responses: list[dict]) -> None:
    """Check raw values, before pandas can silently convert their types."""
    if not responses:
        raise ValidationError("snapshot has no repositories")
    errors, seen = [], set()
    for i, repo in enumerate(responses):
        missing = [c for c in REQUIRED if repo.get(c) is None]
        if missing:
            errors.append(f"row {i}: missing {missing}")
            continue
        for column in ["id", *COUNT_COLUMNS]:
            value = repo[column]
            if type(value) is not int:  # also rejects bool, float, str
                errors.append(f"row {i}: {column} is not an integer: {value!r}")
            elif value < 0:
                errors.append(f"row {i}: {column} is negative: {value}")
        if repo["id"] in seen:
            errors.append(f"row {i}: duplicate id {repo['id']}")
        seen.add(repo["id"])
    if errors:
        raise ValidationError("; ".join(errors))


def to_frame(snapshot: dict) -> pd.DataFrame:
    responses = [r["response"] for r in snapshot["repositories"]]
    validate(responses)
    df = pd.DataFrame([{c: r[c] for c in REQUIRED} for r in responses])
    df = df.rename(columns=COLUMNS)
    df["pushed_at"] = pd.to_datetime(df["pushed_at"], utc=True).dt.floor("ms")
    df["collected_at"] = pd.Timestamp(snapshot["collected_at"]).floor("ms")
    return df[SCHEMA.names]


def transform(raw_path: Path, root: Path = CURATED_ROOT) -> Path:
    snapshot = json.loads(raw_path.read_text(encoding="utf-8"))
    table = pa.Table.from_pandas(
        to_frame(snapshot), schema=SCHEMA, preserve_index=False
    )
    path = root / f"snapshot_date={snapshot['collected_at'][:10]}" / "metrics.parquet"
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    pq.write_table(table, tmp)
    written = pq.ParquetFile(tmp).read()  # read back before publishing
    if not written.schema.equals(SCHEMA) or written.num_rows != table.num_rows:
        tmp.unlink()
        raise ValidationError("read-back check failed")
    tmp.replace(path)
    return path


def main(argv: list[str]) -> int:
    if argv:
        raw_path = RAW_ROOT / f"snapshot_date={argv[0]}" / "snapshot.json"
    else:
        found = sorted(RAW_ROOT.glob("snapshot_date=*/snapshot.json"))
        if not found:
            print("ERROR: no snapshot.json found", file=sys.stderr)
            return 1
        raw_path = found[-1]
    try:
        print(transform(raw_path))
    except (OSError, KeyError, ValueError, ValidationError) as e:
        print(f"ERROR: {raw_path}: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))