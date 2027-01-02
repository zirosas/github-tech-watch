"""Lambda entry point: collect (or reuse) Raw, then build Curated."""
import json
import os
import tempfile
from datetime import date as Date, datetime, timezone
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


def log(**fields) -> None:
    """One JSON object per line, searchable in CloudWatch Logs Insights."""
    print(json.dumps(fields, ensure_ascii=False))


def target_date(event: dict) -> str:
    """Manual "date" first, then the scheduled time, then today (all UTC)."""
    if event.get("date"):
        return Date.fromisoformat(event["date"]).isoformat()
    if event.get("scheduled_time"):
        when = datetime.fromisoformat(event["scheduled_time"])
        return when.astimezone(timezone.utc).date().isoformat()
    return f"{fetch.utc_now():%Y-%m-%d}"


def run(event: dict, s3, bucket: str, names: list[str], workdir: Path) -> dict:
    today = f"{fetch.utc_now():%Y-%m-%d}"
    date = target_date(event)
    raw_key = RAW_KEY.format(date)
    local_root = workdir / "raw"
    raw_path = fetch.snapshot_path(local_root, date)

    fetched = 0
    reused = exists(s3, bucket, raw_key)
    if reused:
        raw_path.parent.mkdir(parents=True, exist_ok=True)
        s3.download_file(bucket, raw_key, str(raw_path))
    else:
        if date != today:  # current values must not fill past dates
            raise ValueError(f"no Raw for {date}; past dates cannot be collected")
        snapshot = fetch.collect(names, fetch.GitHubClient(token=get_token()))
        fetched = len(snapshot["repositories"])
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
    log(status="success", target_date=date, fetched_count=fetched,
        processed_count=result["rows"], raw_reused=reused)
    return result


def lambda_handler(event, context):
    event = event or {}
    try:
        names = [n.strip() for n in os.environ["REPOS"].split(",") if n.strip()]
        with tempfile.TemporaryDirectory() as tmp:
            return run(event, boto3.client("s3"), os.environ["BUCKET"],
                       names, Path(tmp))
    except Exception as e:
        log(status="error", event=event, error_type=type(e).__name__,
            error=str(e))
        raise  # keep the invocation failed so the alarm fires
