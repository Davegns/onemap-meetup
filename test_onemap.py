import io
import json
import urllib.error

import onemap

JWT = "eyJ" + "a" * 300 + "." + "b" * 10 + "." + "c" * 10


class FakeResponse:
    def __init__(self, payload: dict) -> None:
        self._payload = json.dumps(payload).encode()

    def read(self) -> bytes:
        return self._payload

    def __enter__(self) -> "FakeResponse":
        return self

    def __exit__(self, *exc) -> bool:
        return False


def test_short_stored_token_is_ignored(monkeypatch) -> None:
    monkeypatch.setattr(onemap.vault, "load_token", lambda: "Dave1234567890ab")
    monkeypatch.setattr(onemap.vault, "load_credentials", lambda: (None, None))
    assert onemap.OneMapClient().has_token is False


def test_jwt_shaped_stored_token_is_used(monkeypatch) -> None:
    monkeypatch.setattr(onemap.vault, "load_token", lambda: JWT)
    assert onemap.OneMapClient().has_token is True


def test_explicit_token_is_trusted() -> None:
    assert onemap.OneMapClient(token="anything").has_token is True


def test_expired_token_is_refreshed_from_credentials(monkeypatch) -> None:
    calls = {"search": 0}

    def fake_urlopen(request, timeout=30, context=None):
        url = request.full_url
        if "auth/post/getToken" in url:
            return FakeResponse({"access_token": JWT})
        calls["search"] += 1
        if calls["search"] <= 2:
            raise urllib.error.HTTPError(
                url, 401, "Unauthorized", {}, io.BytesIO(b'{"message":"Unauthorized"}')
            )
        return FakeResponse({"results": []})

    monkeypatch.setattr(onemap.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(onemap.vault, "load_credentials", lambda: ("a@b.com", "pw"))
    monkeypatch.setattr(onemap.vault, "save_token", lambda *a, **k: None)

    client = onemap.OneMapClient(token=JWT, throttle_seconds=0)
    result = client._get("/common/elastic/search", {"searchVal": "x"}, retries=0)

    assert result == {"results": []}
    assert calls["search"] == 3
