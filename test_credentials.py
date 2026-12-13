from pathlib import Path

import credential_store as vault

JWT = "eyJ" + "a" * 400 + "." + "b" * 20 + "." + "c" * 20


def _use_temp_store(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr(vault, "CONFIG_DIR", tmp_path)
    monkeypatch.setattr(vault, "TOKEN_FILE", tmp_path / "token")
    monkeypatch.delenv("ONEMAP_TOKEN", raising=False)


def test_long_token_is_written_to_private_file(monkeypatch, tmp_path) -> None:
    _use_temp_store(monkeypatch, tmp_path)
    monkeypatch.setattr(vault, "_keychain_get", lambda account: None)
    monkeypatch.setattr(vault, "_keychain_delete", lambda account: None)

    vault.save_token(JWT)

    assert (tmp_path / "token").read_text().strip() == JWT
    assert (tmp_path / "token").stat().st_mode & 0o777 == 0o600
    assert vault.load_token() == JWT


def test_short_token_stays_in_keychain(monkeypatch, tmp_path) -> None:
    _use_temp_store(monkeypatch, tmp_path)
    saved: list[tuple[str, str]] = []
    monkeypatch.setattr(
        vault, "_keychain_set", lambda account, value: saved.append((account, value)) or True
    )

    vault.save_token("short-value")

    assert saved == [("token", "short-value")]
    assert not (tmp_path / "token").exists()


def test_truncated_keychain_token_is_ignored(monkeypatch, tmp_path) -> None:
    _use_temp_store(monkeypatch, tmp_path)
    monkeypatch.setattr(vault, "_keychain_get", lambda account: "D" * 128)

    assert vault.load_token() is None


def test_environment_token_wins(monkeypatch, tmp_path) -> None:
    _use_temp_store(monkeypatch, tmp_path)
    monkeypatch.setenv("ONEMAP_TOKEN", "env-token")

    assert vault.load_token() == "env-token"
