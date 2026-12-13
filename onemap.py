"""Minimal, dependency-free OneMap API client.

Auth: OneMap issues a personal access token (valid ~3 days) from
POST /api/auth/post/getToken with an email/password pair. Tokens are read from
the Keychain via secrets.py or the ONEMAP_TOKEN environment variable.
"""

from __future__ import annotations

import json
import re
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass

import credential_store as vault

BASE = "https://www.onemap.gov.sg/api"
USER_AGENT = "onemap-meetup/1.0"
MAX_LOCATIONS = 10
POSTAL_RE = re.compile(r"^(?:S)?(\d{6})$", re.IGNORECASE)


def _ssl_context() -> ssl.SSLContext:
    paths = []
    try:
        import certifi

        paths.append(certifi.where())
    except Exception:
        pass
    paths.extend(["/etc/ssl/cert.pem", "/usr/local/etc/openssl@3/cert.pem"])
    for path in paths:
        try:
            return ssl.create_default_context(cafile=path)
        except (OSError, ssl.SSLError):
            continue
    return ssl.create_default_context()


class OneMapError(RuntimeError):
    pass


class AuthError(OneMapError):
    pass


@dataclass
class Place:
    query: str
    name: str
    address: str
    lat: float
    lng: float
    postal: str = ""
    source: str = "search"

    @property
    def label(self) -> str:
        return self.name or self.address or self.query


@dataclass
class Resolved:
    raw: str
    label: str
    place: Place | None
    error: str | None = None


def normalise_postal(value: str) -> str | None:
    match = POSTAL_RE.match(value.strip().replace(" ", ""))
    return match.group(1) if match else None


class OneMapClient:
    def __init__(self, token: str | None = None, throttle_seconds: float = 0.12) -> None:
        if token:
            self._token: str | None = token.strip()
        else:
            stored = vault.load_token()
            # Ignore a truncated or malformed token so email/password can take over.
            self._token = stored if stored and vault.looks_like_token(stored) else None
        self._throttle = throttle_seconds
        self._last_call = 0.0
        self._lock = threading.Lock()
        self._cache = vault.load_cache()
        self._auth_style: str | None = None  # "raw" or "bearer"

    # ----------------------------------------------------------------- auth
    @property
    def has_token(self) -> bool:
        return bool(self._token)

    def token(self) -> str:
        if self._token:
            return self._token
        email, password = vault.load_credentials()
        if not (email and password):
            raise AuthError(
                "OneMap needs an access token. Run store_credentials.py, "
                "or register free at https://www.onemap.gov.sg/apidocs/register"
            )
        payload = json.dumps({"email": email, "password": password}).encode()
        request = urllib.request.Request(
            f"{BASE}/auth/post/getToken", data=payload,
            headers={"Content-Type": "application/json", "User-Agent": USER_AGENT},
        )
        try:
            with urllib.request.urlopen(request, timeout=25, context=_ssl_context()) as response:
                data = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            raise AuthError(f"OneMap rejected the saved credentials ({exc.code}).") from exc
        except urllib.error.URLError as exc:
            raise AuthError(f"Could not reach OneMap: {exc.reason}") from exc
        token = (data.get("access_token") or "").strip()
        if not token:
            raise AuthError("OneMap did not return an access token.")
        self._token = token
        vault.save_token(token)
        return token

    def set_token(self, token: str) -> None:
        self._token = token.strip()
        self._auth_style = None

    # -------------------------------------------------------------- requests
    def _throttle_wait(self) -> None:
        gap = time.monotonic() - self._last_call
        if gap < self._throttle:
            time.sleep(self._throttle - gap)
        self._last_call = time.monotonic()

    def _get(self, path: str, params: dict[str, str], retries: int = 2) -> dict:
        url = f"{BASE}{path}?{urllib.parse.urlencode(params)}"
        refreshed = False

        while True:
            token = self.token()
            styles = [self._auth_style] if self._auth_style else ["raw", "bearer"]
            last_error: Exception | None = None
            unauthorized = False

            for attempt in range(retries + 1):
                for style in [s for s in styles if s]:
                    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
                    headers["Authorization"] = token if style == "raw" else f"Bearer {token}"
                    request = urllib.request.Request(url, headers=headers)
                    self._throttle_wait()
                    try:
                        with urllib.request.urlopen(request, timeout=30, context=_ssl_context()) as response:
                            self._auth_style = style
                            return json.loads(response.read().decode("utf-8"))
                    except urllib.error.HTTPError as exc:
                        body = exc.read().decode("utf-8", "replace")[:200]
                        last_error = OneMapError(f"HTTP {exc.code}: {body}")
                        if exc.code in (401, 403):
                            unauthorized = True
                            continue
                        if exc.code == 429:
                            time.sleep(2 + attempt * 2)
                            break
                        raise last_error from exc
                    except urllib.error.URLError as exc:
                        last_error = OneMapError(f"Network error: {exc.reason}")
                        time.sleep(1 + attempt)
                    break

            if not refreshed and unauthorized and vault.load_credentials()[0]:
                # The saved token expired or was revoked; mint a new one.
                refreshed = True
                self._token = None
                self._auth_style = None
                continue
            raise last_error or OneMapError("OneMap request failed")

    # ---------------------------------------------------------------- search
    def search(self, query: str) -> list[Place]:
        key = f"search:{query.strip().lower()}"
        if key in self._cache:
            return [Place(**item) for item in self._cache[key]]

        data = self._get("/common/elastic/search", {
            "searchVal": query.strip(), "returnGeom": "Y",
            "getAddrDetails": "Y", "pageNum": "1",
        })
        places: list[Place] = []
        for result in data.get("results", [])[:8]:
            try:
                lat, lng = float(result["LATITUDE"]), float(result["LONGITUDE"])
            except (KeyError, TypeError, ValueError):
                continue
            places.append(Place(
                query=query, name=(result.get("SEARCHVAL") or "").strip(),
                address=(result.get("ADDRESS") or "").strip(),
                lat=lat, lng=lng, postal=(result.get("POSTAL") or "").strip(),
            ))

        self._cache[key] = [place.__dict__ for place in places]
        vault.save_cache(self._cache)
        return places

    def revgeocode(self, lat: float, lng: float) -> str:
        key = f"rev:{lat:.6f},{lng:.6f}"
        if key in self._cache:
            return self._cache[key]
        try:
            data = self._get("/public/revgeocode", {
                "location": f"{lat:.6f},{lng:.6f}", "buffer": "80",
                "addressType": "All", "otherFeatures": "N",
            })
        except OneMapError:
            return ""
        results = data.get("GeocodeInfo") or []
        address = ""
        if results:
            first = results[0]
            parts = [first.get("BUILDINGNAME"), first.get("ROAD"),
                     first.get("BLOCK"), first.get("POSTALCODE")]
            address = " ".join(p for p in parts if p and p != "NIL").strip()
        if address:
            self._cache[key] = address
            vault.save_cache(self._cache)
        return address

    # -------------------------------------------------------------- resolve
    def resolve(self, raw_input: str) -> Resolved:
        label, query = split_label(raw_input)
        if not query:
            return Resolved(raw_input, label, None, "empty")

        postal = normalise_postal(query)
        attempts = [postal] if postal else []
        if not postal:
            attempts = [query]
            if query.lower().endswith("singapore"):
                attempts.append(query[: -len("singapore")].strip(" ,"))
        else:
            attempts.append(f"{postal} Singapore")

        for candidate in attempts:
            try:
                places = self.search(candidate)
            except AuthError:
                raise
            except OneMapError as exc:
                return Resolved(raw_input, label, None, str(exc))
            if not places:
                continue
            best = places[0]
            if postal:
                exact = next((p for p in places if p.postal == postal), best)
                best = exact
            return Resolved(raw_input, label, best)
        return Resolved(raw_input, label, None, "not found")


def split_label(line: str) -> tuple[str, str]:
    """'Alice - 238823' -> ('Alice', '238823'). Also accepts ':' and '|'."""
    text = line.strip()
    for separator in ("|", ":", " - ", "\t"):
        if separator in text:
            left, right = text.split(separator, 1)
            left, right = left.strip(), right.strip()
            if left and right:
                return left, right
    return "", text
