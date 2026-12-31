"""Generate a weekly Markdown report from Athena."""
import argparse
import json
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import boto3
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
QUERY_FILE = ROOT / "sql" / "06_weekly_summary.sql"
REGION = "ap-southeast-2"
WORKGROUP = "github-tech-watch"
TABLES = {False: "github_tech_watch.metrics", True: "github_tech_watch.metrics_test"}
COLUMNS = ["repo_name", "days", "first_date", "last_date", "stars",
           "star_diff", "forks", "fork_diff", "pushed_at"]


class QueryError(Exception):
    pass


def run_query(client, sql: str, timeout: float = 60, sleep=time.sleep) -> list[dict]:
    query_id = client.start_query_execution(
        QueryString=sql, WorkGroup=WORKGROUP)["QueryExecutionId"]
    deadline = time.monotonic() + timeout
    while True:
        status = client.get_query_execution(
            QueryExecutionId=query_id)["QueryExecution"]["Status"]
        state = status["State"]
        if state == "SUCCEEDED":
            break
        if state in ("FAILED", "CANCELLED"):
            raise QueryError(f"{state}: {status.get('StateChangeReason', '')}")
        if time.monotonic() >= deadline:
            client.stop_query_execution(QueryExecutionId=query_id)
            raise QueryError(f"timed out after {timeout:.0f}s")
        sleep(1)

    rows, header = [], None
    pages = client.get_paginator("get_query_results").paginate(
        QueryExecutionId=query_id)
    for page in pages:
        for row in page["ResultSet"]["Rows"]:
            values = [cell.get("VarCharValue") for cell in row["Data"]]
            if header is None:  # only the first page starts with the header
                header = values
            else:
                rows.append(dict(zip(header, values)))
    return rows


def signed(value) -> str:
    return "N/A" if pd.isna(value) else f"{int(value):+,}"


def to_markdown(rows: list[dict], start: str, end: str, tracked: list[str]) -> str:
    df = pd.DataFrame(rows, columns=COLUMNS)
    for column in ["days", "stars", "star_diff", "forks", "fork_diff"]:
        df[column] = pd.to_numeric(df[column]).astype("Int64")
    missing = [n for n in tracked if n not in set(df["repo_name"])]
    names = [*df["repo_name"], *missing]
    lines = [
        f"# GitHub Weekly Report ({start} to {end})",
        "",
        f"- Period (UTC): {start} to {end}",
        f"- Repositories: {', '.join(names) or 'none'}",
        "",
        "| Repository | Observed | Days | Stars | Star change | Forks | Fork change | Last push (UTC) |",
        "|---|---|--:|--:|--:|--:|--:|---|",
    ]
    for r in df.itertuples():
        lines.append(
            f"| {r.repo_name} | {r.first_date} to {r.last_date} | {r.days} "
            f"| {r.stars:,} | {signed(r.star_diff)} "
            f"| {r.forks:,} | {signed(r.fork_diff)} | {str(r.pushed_at)[:16]} |"
        )
    for name in missing:
        lines.append(f"| {name} | No data | 0 | - | N/A | - | N/A | - |")
    if missing or (df["days"] < 2).any():
        lines += ["", "> Changes are not calculated for repositories with fewer than 2 days of data."]
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    today = datetime.now(timezone.utc).date()
    parser = argparse.ArgumentParser()
    parser.add_argument("--end", type=date.fromisoformat, default=today)
    parser.add_argument("--start", type=date.fromisoformat)
    parser.add_argument("--test", action="store_true", help="use the test table")
    args = parser.parse_args(argv)
    start = args.start or args.end - timedelta(days=6)
    if start > args.end:
        parser.error("--start must not be after --end")

    sql = QUERY_FILE.read_text(encoding="utf-8").format(
        table=TABLES[args.test], start=start, end=args.end)
    try:
        rows = run_query(boto3.client("athena", region_name=REGION), sql)
    except QueryError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1
    tracked = [] if args.test else json.loads((ROOT / "repos.json").read_text())
    suffix = "_test" if args.test else ""
    out = ROOT / "reports" / f"weekly_{args.end}{suffix}.md"
    out.parent.mkdir(exist_ok=True)
    out.write_text(to_markdown(rows, str(start), str(args.end), tracked),
                   encoding="utf-8")
    print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
