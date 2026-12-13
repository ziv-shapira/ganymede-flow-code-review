import json
import tomllib

import ganymede_flow
import pytest

from ganymede_review import cli, license_key, settings
from ganymede_review.settings import SettingsError

OPENROUTER = """\
[providers.openrouter]
kind = "openai"
key_env = "OPENROUTER_API_KEY"
base_url = "https://openrouter.ai/api/v1"

[models]
default = "openrouter:anthropic/claude-haiku-5.5"

[prices."openrouter:anthropic/claude-haiku-5.5"]
input = 0.10
output = 0.50
"""


def write(root, text, name=settings.FILE):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_no_settings_runs_the_pack_as_it_is(tmp_path):
    assert settings.find(tmp_path, None) is None
    with settings.project(cli.PACK, None) as folder:
        assert folder == cli.PACK


def test_the_default_file_is_found(tmp_path):
    assert settings.find(tmp_path, None) is None
    path = write(tmp_path, OPENROUTER)
    assert settings.find(tmp_path, None) == path


def test_a_file_with_a_byte_order_mark_is_read(tmp_path):
    # Windows PowerShell 5.1 (`Out-File -Encoding utf8`) starts the file with a BOM
    path = tmp_path / "review.toml"
    path.write_bytes(b"\xef\xbb\xbf" + OPENROUTER.encode("utf-8"))
    assert "openrouter" in settings.read(path)


def test_a_file_given_must_exist(tmp_path):
    with pytest.raises(SettingsError, match="not found"):
        settings.find(tmp_path, "models.toml")
    path = write(tmp_path, OPENROUTER, "models.toml")
    assert settings.find(tmp_path, "models.toml") == path


def test_settings_are_added_to_a_copy_that_is_removed_afterwards(tmp_path):
    path = write(tmp_path, OPENROUTER)
    pack_toml = (cli.PACK / "ganymede.toml").read_text(encoding="utf-8")
    with settings.project(cli.PACK, path) as folder:
        assert folder != cli.PACK
        merged = tomllib.loads((folder / "ganymede.toml").read_text(encoding="utf-8"))
        assert merged["project"]["name"] == "ganymede-review"
        assert merged["models"]["default"] == "openrouter:anthropic/claude-haiku-5.5"
        assert merged["providers"]["openrouter"]["key_env"] == "OPENROUTER_API_KEY"
        # ganymede-flow takes the merged project: it checks, its tests pass, and prices reach the estimate
        with ganymede_flow.load(folder, journal=":memory:") as app:
            assert not any(d.is_error for ds in app.check().values() for d in ds)
            assert all(r.passed for r in app.test())
            assert app.estimate("review")["cost_usd"] is not None
    assert not folder.exists()
    assert (cli.PACK / "ganymede.toml").read_text(encoding="utf-8") == pack_toml   # the pack itself is untouched


@pytest.mark.parametrize("text, message", [
    ('[host]\npaths = ["/elsewhere"]\n', r"only \[providers\], \[models\] and \[prices\], not \[host\]"),
    ('[run]\nmax_rounds = 99\n', r"not \[run\]"),
    ('[capabilities]\n"x" = []\n', r"not \[capabilities\]"),
    ('[providers.openrouter]\nkind = "openai"\napi_key = "sk-or-123"\n', "key_env"),
    ('[providers.openrouter]\nkind = "openai"\nmodel = "x"\n', "unknown key `model`"),
    ('providers = 3\n', "must be a table|only"),
    ('[models\n', "review.toml"),
])
def test_settings_that_are_refused(tmp_path, text, message):
    path = write(tmp_path, text)
    with pytest.raises(SettingsError, match=message):
        settings.read(path)


def test_the_command_reports_bad_settings_before_calling_a_model(tmp_path, monkeypatch, signer, capsys):
    monkeypatch.setenv("GITHUB_REPOSITORY", "owner/repo")
    monkeypatch.setattr(license_key, "PUBLIC_KEYS", signer.public_keys)
    monkeypatch.setenv(license_key.ENV, signer.key())
    write(tmp_path, '[host]\npaths = ["."]\n')
    write(tmp_path, json.dumps({"prd_path": "PRD.md", "requirements": [], "non_goals": [], "process_rules": []}),
          ".ganymede/review-rules.json")
    assert cli.main(["--root", str(tmp_path), "run", "--base", "main"]) == 4
    assert "not [host]" in capsys.readouterr().err
