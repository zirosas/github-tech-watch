"""Lambda entry point: collect (or reuse) Raw, then build Curated."""
import os
import tempfile
from functools import lru_cache
from pathlib import Path

import boto3

import fetch
import transform

RAW_KEY = "raw/github/snapshot_date={}/snapshot.json"
CURATED_KEY = "curated/github/snapshot_date={}/metrics.parquet"


@lru_cache
def get_token() -> str | None:
    name = os.environ.get("TOKEN_PARAM")
    if not name:
        return None
    ssm = boto3.client("ssm")
    return ssm.get_parameter(Name=name, WithDecryption=True)["Parameter"]["Value"]


def exists(s3, bucket: str, key: str) -> bool:
    found = s3.list_objects_v2(Bucket=bucket, Prefix=key, MaxKeys=1)
    return found["KeyCount"] > 0


def run(event: dict, s3, bucket: str, names: list[str], workdir: Path) -> dict:
    today = f"{fetch.utc_now():%Y-%m-%d}"
    date = event.get("date") or today
    raw_key = RAW_KEY.format(date)
    local_root = workdir / "raw"
    raw_path = fetch.snapshot_path(local_root, date)

    reused = exists(s3, bucket, raw_key)
    if reused:
        raw_path.parent.mkdir(parents=True, exist_ok=True)
        s3.download_file(bucket, raw_key, str(raw_path))
    else:
        if date != today:  # current values must not fill past dates
            raise ValueError(f"no Raw for {date}; past dates cannot be collected")
        snapshot = fetch.collect(names, fetch.GitHubClient(token=get_token()))
        raw_path = fetch.save(snapshot, local_root)
        date = snapshot["collected_at"][:10]
        raw_key = RAW_KEY.format(date)
        s3.upload_file(str(raw_path), bucket, raw_key)

    curated = transform.transform(raw_path, workdir / "curated")
    curated_key = CURATED_KEY.format(date)
    s3.upload_file(str(curated), bucket, curated_key)
    result = {
        "raw_key": raw_key,
        "curated_key": curated_key,
        "rows": transform.pq.ParquetFile(curated).metadata.num_rows,
        "raw_reused": reused,
    }
    print(result)
    return result


def lambda_handler(event, context):
    names = [n.strip() for n in os.environ["REPOS"].split(",") if n.strip()]
    with tempfile.TemporaryDirectory() as tmp:
        return run(event or {}, boto3.client("s3"), os.environ["BUCKET"],
                   names, Path(tmp))
