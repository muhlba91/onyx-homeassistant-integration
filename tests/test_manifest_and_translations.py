"""Tests for manifest dependency alignment and translation parity."""

import importlib.metadata
import json
from pathlib import Path

INTEGRATION_DIR = Path(__file__).parent.parent / "custom_components" / "hella_onyx"


def _key_tree(obj: object) -> object:
    if isinstance(obj, dict):
        return {key: _key_tree(value) for key, value in obj.items()}
    return None


def test_manifest_onyx_client_matches_installed_version():
    manifest = json.loads((INTEGRATION_DIR / "manifest.json").read_text())
    installed = importlib.metadata.version("onyx-client")
    assert f"onyx-client=={installed}" in manifest["requirements"]


def test_strings_and_en_translations_match():
    strings = json.loads((INTEGRATION_DIR / "strings.json").read_text())
    en = json.loads((INTEGRATION_DIR / "translations" / "en.json").read_text())
    assert _key_tree(strings) == _key_tree(en)
    for key in (
        "invalid_code",
        "invalid_local_address",
        "missing_credentials",
        "cannot_connect",
        "invalid_auth",
        "api_version_unsupported",
        "unknown",
    ):
        assert key in strings["config"]["error"]
    for key in ("already_configured", "reauth_successful", "wrong_account"):
        assert key in strings["config"]["abort"]
    assert "invalid_local_address" in strings["options"]["error"]
