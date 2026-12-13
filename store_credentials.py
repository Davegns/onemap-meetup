#!/usr/bin/env python3
"""Store OneMap credentials in the macOS Keychain, without echoing them.

Run it yourself in Terminal:
    python3 store_credentials.py

Nothing is printed, logged or written to shell history: input is read with
getpass and handed to /usr/bin/security on stdin.
"""

from __future__ import annotations

import getpass
import sys

import credential_store as vault


def ask(prompt: str) -> str:
    value = getpass.getpass(prompt).strip()
    if not value:
        print("Nothing entered - cancelled.")
        raise SystemExit(1)
    return value


def main() -> None:
    print("OneMap credentials -> macOS Keychain")
    print("------------------------------------")
    print("1) Token only        (works ~3 days)")
    print("2) Email + password  (the app fetches fresh tokens automatically)")
    choice = input("Choose 1 or 2: ").strip() or "1"

    if choice == "2":
        email = ask("OneMap email: ")
        password = ask("OneMap password: ")
        if not vault.save_credentials(email, password):
            print("Could not write to the Keychain on this system.")
            raise SystemExit(1)
        vault.clear_token()
        print("\nSaved email + password. The app will refresh tokens on its own.")
        return

    token = ask("Paste the access token (input hidden): ")
    if not vault.looks_like_token(token):
        print(f"\nThat does not look like a OneMap token: got {len(token)} characters.")
        print("A valid token is a long JWT (three dot-separated parts, ~700+ chars)")
        print("and starts with \"eyJ\". Nothing was saved - please run this again")
        print("and paste the full access_token value.")
        raise SystemExit(1)
    vault.save_token(token, remember=True)
    print(f"\nToken saved to the Keychain ({len(token)} characters). You can close this window.")


if __name__ == "__main__":
    main()
