import json
from pathlib import Path

import pyarrow.parquet as pq
import pytest

import transform

FIXTURE = Path(__file__).parent / "fixtures" / "snapshot.json"


def load():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def test_three_typed_rows(tmp_path):
    path = transform.transform(FIXTURE, tmp_path)
    table = pq.ParquetFile(path).read()
    assert path.parent.name == "snapshot_date=2026-01-01"
    assert table.num_rows == 3
    assert table.schema.equals(transform.SCHEMA)
    assert table.column("stars").to_pylist() == [100, 200, 300]


@pytest.mark.parametrize("column, value, message", [
    ("stargazers_count", None, "missing"),
    ("forks_count", -1, "negative"),
    ("forks_count", 1.0, "not an integer"),
    ("stargazers_count", "5", "not an integer"),
    ("forks_count", True, "not an integer"),
    ("id", 1, "duplicate id"),
])
def test_invalid_data_writes_nothing(tmp_path, column, value, message):
    snapshot = load()
    snapshot["repositories"][1]["response"][column] = value
    raw = tmp_path / "snapshot.json"
    raw.write_text(json.dumps(snapshot))
    out = tmp_path / "curated"
    with pytest.raises(transform.ValidationError, match=message):
        transform.transform(raw, out)
    assert not out.exists()
