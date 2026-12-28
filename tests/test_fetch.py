from unittest.mock import Mock

import pytest
import requests

import fetch


def response(status, body=None, headers=None, text=""):
    return Mock(status_code=status, headers=headers or {}, text=text,
                json=Mock(return_value=body))


def client_with(*results):
    session, sleep = Mock(), Mock()
    session.get.side_effect = list(results)
    return fetch.GitHubClient(session=session, sleep=sleep), session, sleep


def test_success_collects_all():
    client, session, _ = client_with(response(200, {"id": 1}), response(200, {"id": 2}))
    snap = fetch.collect(["a/b", "c/d"], client)
    assert [r["response"]["id"] for r in snap["repositories"]] == [1, 2]
    assert snap["collected_at"].endswith("+00:00")
    assert session.get.call_args.kwargs["timeout"] == fetch.TIMEOUT
    assert "Authorization" not in session.get.call_args.kwargs["headers"]


@pytest.mark.parametrize("status", [401, 403, 404])
def test_client_error_is_not_retried(status):
    client, session, _ = client_with(response(status))
    with pytest.raises(fetch.FetchError, match=str(status)):
        client.get_repo("a/b")
    assert session.get.call_count == 1


@pytest.mark.parametrize("failure", [response(502), requests.Timeout()])
def test_transient_failure_is_retried(failure):
    client, _, sleep = client_with(failure, response(200, {"id": 1}))
    assert client.get_repo("a/b") == {"id": 1}
    sleep.assert_called_once_with(1)


def test_gives_up_after_max_attempts():
    client, session, _ = client_with(*[response(500)] * 3)
    with pytest.raises(fetch.FetchError, match="after 3 attempts"):
        client.get_repo("a/b")
    assert session.get.call_count == 3


@pytest.mark.parametrize("status", [403, 429])
def test_short_rate_limit_waits(status):
    limited = response(status, headers={"retry-after": "5"})
    client, _, sleep = client_with(limited, response(200, {"id": 1}))
    client.get_repo("a/b")
    sleep.assert_called_once_with(5.0)


def test_long_rate_limit_fails(monkeypatch):
    monkeypatch.setattr(fetch.time, "time", lambda: 1000.0)
    limited = response(403, headers={"x-ratelimit-remaining": "0",
                                     "x-ratelimit-reset": "4600"})
    client, _, sleep = client_with(limited)
    with pytest.raises(fetch.FetchError, match="needs 3601s"):
        client.get_repo("a/b")
    sleep.assert_not_called()


def test_partial_failure_saves_nothing(tmp_path, monkeypatch):
    (tmp_path / "repos.json").write_text('["a/b", "c/d"]')
    monkeypatch.chdir(tmp_path)
    client, _, _ = client_with(response(200, {"id": 1}), response(404))
    monkeypatch.setattr(fetch, "GitHubClient", lambda **_: client)
    assert fetch.main() == 1
    assert not (tmp_path / "data").exists()


def test_same_day_rerun_reuses_raw(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    path = fetch.snapshot_path(fetch.RAW_ROOT, f"{fetch.utc_now():%Y-%m-%d}")
    path.parent.mkdir(parents=True)
    path.write_text("{}")
    monkeypatch.setattr(fetch, "GitHubClient", Mock(side_effect=AssertionError))
    assert fetch.main() == 0
    assert path.read_text() == "{}"
