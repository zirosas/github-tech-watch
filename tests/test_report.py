import sys
from pathlib import Path
from unittest.mock import Mock

import pytest

import report


def cells(*values):
    return {"Data": [{} if v is None else {"VarCharValue": v} for v in values]}


def athena(state="SUCCEEDED", pages=()):
    client = Mock()
    client.start_query_execution.return_value = {"QueryExecutionId": "q"}
    client.get_query_execution.return_value = {
        "QueryExecution": {"Status": {"State": state, "StateChangeReason": "boom"}}}
    client.get_paginator.return_value.paginate.return_value = [
        {"ResultSet": {"Rows": list(rows)}} for rows in pages]
    return client


def test_paging_and_null():
    client = athena(pages=[[cells("a", "b"), cells("1", None)], [cells("2", "3")]])
    assert report.run_query(client, "x") == [
        {"a": "1", "b": None}, {"a": "2", "b": "3"}]


@pytest.mark.parametrize("state", ["FAILED", "CANCELLED"])
def test_failure(state):
    with pytest.raises(report.QueryError, match="boom"):
        report.run_query(athena(state), "x")


def test_timeout_stops_query():
    client = athena("RUNNING")
    with pytest.raises(report.QueryError, match="timed out"):
        report.run_query(client, "x", timeout=0)
    client.stop_query_execution.assert_called_once_with(QueryExecutionId="q")


def test_report_diffs_and_shortage():
    values = ["example/test-repo", "2", "2026-12-01", "2026-12-02",
              "105", "5", "12", "2", "2026-12-02 00:00:00.000"]
    rows = [dict(zip(report.COLUMNS, values))]
    text = report.to_markdown(rows, "2026-12-01", "2026-12-07", ["no/data"])
    assert "| 105 | +5 | 12 | +2 |" in text
    assert "| no/data | No data |" in text
