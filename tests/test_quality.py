import json
from pathlib import Path
from unittest.mock import Mock

import duckdb
import pytest
import requests

import fetch
import transform

ROOT = Path(__file__).resolve().parent.parent
FIXTURE = ROOT / "tests" / "fixtures" / "snapshot.json"


def test_repeated_timeout_fails():
    session = Mock()
    session.get.side_effect = requests.Timeout()
    client = fetch.GitHubClient(session=session, sleep=Mock())
    with pytest.raises(fetch.FetchError, match="Timeout"):
        client.get_repo("a/b")
    assert session.get.call_count == fetch.MAX_ATTEMPTS


@pytest.mark.parametrize("field", transform.REQUIRED)
def test_absent_required_field(tmp_path, field):
    snapshot = json.loads(FIXTURE.read_text(encoding="utf-8"))
    del snapshot["repositories"][0]["response"][field]
    with pytest.raises(transform.ValidationError, match="missing"):
        transform.to_frame(snapshot)


def summarize(days: list[tuple[str, int]]) -> tuple:
    """Run the weekly SQL on a local table: [(date, stars), ...]."""
    con = duckdb.connect()
    con.execute(
        "CREATE TABLE m (repo_id INT, repo_name TEXT, stars INT, forks INT,"
        " pushed_at TIMESTAMP, snapshot_date TEXT)")
    for day, stars in days:
        con.execute("INSERT INTO m VALUES (1, 'a/b', ?, 1, NULL, ?)", [stars, day])
    sql = (ROOT / "sql" / "06_weekly_summary.sql").read_text(encoding="utf-8")
    cur = con.execute(sql.format(table="m", start="2026-12-01", end="2026-12-07"))
    row = dict(zip([d[0] for d in cur.description], cur.fetchone()))
    return row["days"], row["star_diff"]


def test_missing_days_compare_first_and_last():
    assert summarize([("2026-12-01", 100), ("2026-12-05", 105)]) == (2, 5)


def test_single_day_has_no_diff():
    assert summarize([("2026-12-03", 100)]) == (1, None)
