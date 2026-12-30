import json
import shutil
from pathlib import Path
from unittest.mock import Mock

import pytest

import handler

FIXTURE = Path(__file__).parent / "fixtures" / "snapshot.json"
RAW = handler.RAW_KEY.format("2026-01-01")


def fake_s3(has_raw):
    s3 = Mock()
    s3.list_objects_v2.return_value = {"KeyCount": int(has_raw)}
    s3.download_file.side_effect = lambda b, k, dest: shutil.copy(FIXTURE, dest)
    return s3


def test_rerun_reuses_raw(tmp_path, monkeypatch):
    monkeypatch.setattr(handler.fetch, "collect", Mock(side_effect=AssertionError))
    s3 = fake_s3(True)
    first = handler.run({"date": "2026-01-01"}, s3, "b", [], tmp_path / "1")
    second = handler.run({"date": "2026-01-01"}, s3, "b", [], tmp_path / "2")
    assert first == second
    assert first["rows"] == 3 and first["raw_key"] == RAW
    assert all(c.args[2] != RAW for c in s3.upload_file.call_args_list)


def test_past_date_without_raw_fails(tmp_path):
    s3 = fake_s3(False)
    with pytest.raises(ValueError):
        handler.run({"date": "2000-01-01"}, s3, "b", [], tmp_path)
    s3.upload_file.assert_not_called()


def test_new_collection_uploads_both(tmp_path, monkeypatch):
    snapshot = json.loads(FIXTURE.read_text())
    monkeypatch.setattr(handler.fetch, "collect", Mock(return_value=snapshot))
    s3 = fake_s3(False)
    result = handler.run({}, s3, "b", ["a/b"], tmp_path)
    assert [c.args[2] for c in s3.upload_file.call_args_list] == [
        result["raw_key"], result["curated_key"]]
