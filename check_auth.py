#!/usr/bin/env python3
"""Check OneMap credentials without printing the secret."""

from __future__ import annotations

import sys

import onemap
import credential_store as vault


def main() -> int:
    token = vault.load_token()
    email, password = vault.load_credentials()
    if token:
        print(f"Token found in Keychain/env: {len(token)} characters, "
              f"JWT-shaped: {vault.looks_like_token(token)}")
    elif email and password:
        print("Email + password found in Keychain: yes")
    else:
        print("No credentials stored. Run: python3 store_credentials.py")
        return 1

    client = onemap.OneMapClient()
    try:
        places = client.search("238823")
    except Exception as exc:
        print(f"Live check: FAILED - {type(exc).__name__}: {exc}")
        return 2

    print(f"Live check: OK ({len(places)} results for postal code 238823)")
    if places:
        print("  first hit:", places[0].name, "-", places[0].address)
    return 0


if __name__ == "__main__":
    sys.exit(main())
