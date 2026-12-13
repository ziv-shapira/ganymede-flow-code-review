import json
from contextlib import contextmanager

import pytest

from ganymede_review import cli, license_key

RULES = {"prd_path": "prd/PRD.md", "requirements": [{"id": "R-1", "text": "typed", "paths": []}],
         "non_goals": [], "process_rules": []}


class FakeResult:
    def __init__(self, value):
        self._value = value

    def value(self):
        return self._value


class FakeApp:
    def __init__(self, answers):
        self.answers, self.calls = answers, []

    def run(self, flow, **kwargs):
        self.calls.append((flow, kwargs))
        return FakeResult(self.answers[flow])


@pytest.fixture
def repo(tmp_path, monkeypatch, signer):
    (tmp_path / "prd").mkdir()
    (tmp_path / "prd" / "PRD.md").write_text("R-1: typed", encoding="utf-8")
    (tmp_path / "CONTRIBUTING.md").write_text("update the PRD", encoding="utf-8")
    monkeypatch.setenv("GITHUB_REPOSITORY", "owner/repo")
    monkeypatch.setattr(license_key, "PUBLIC_KEYS", signer.public_keys)
    monkeypatch.setenv(license_key.ENV, signer.key())
    return tmp_path


@pytest.fixture
def app(monkeypatch):
    fake = FakeApp({"setup": RULES, "review": {"verdict": "request_changes", "text": "R-1 is broken."}})

    @contextmanager
    def fake_open(root, args):
        yield fake

    monkeypatch.setattr(cli, "_open", fake_open)
    return fake


def test_without_a_key_nothing_runs(repo, app, monkeypatch, capsys):
    monkeypatch.delenv(license_key.ENV)
    assert cli.main(["--root", str(repo), "init"]) == 2
    assert "GANYMEDE_REVIEW_KEY" in capsys.readouterr().err
    assert app.calls == []


def test_a_key_for_another_repo_runs_nothing(repo, app, monkeypatch, capsys):
    monkeypatch.setenv("GITHUB_REPOSITORY", "someone/else")
    assert cli.main(["--root", str(repo), "run", "--base", "main"]) == 2
    assert "not someone/else" in capsys.readouterr().err
    assert app.calls == []


def test_key_reports_the_licence(repo, capsys):
    assert cli.main(["--root", str(repo), "key"]) == 0
    assert "plan team, for owner/repo" in capsys.readouterr().out


def test_init_finds_the_prd_and_guidance_and_writes_the_rules(repo, app):
    assert cli.main(["--root", str(repo), "init"]) == 0
    flow, kwargs = app.calls[0]
    assert flow == "setup"
    assert kwargs["prd_path"] == "prd/PRD.md" and kwargs["guidance_paths"] == ["CONTRIBUTING.md"]
    written = json.loads((repo / ".ganymede" / "review-rules.json").read_text(encoding="utf-8"))
    assert written == RULES
    with pytest.raises(SystemExit, match="--force"):
        cli.main(["--root", str(repo), "init"])


def test_run_reviews_against_the_committed_rules(repo, app, capsys):
    (repo / ".ganymede").mkdir()
    (repo / ".ganymede" / "review-rules.json").write_text(json.dumps(RULES), encoding="utf-8")
    assert cli.main(["--root", str(repo), "run", "--base", "main", "--strict"]) == 1
    assert app.calls[0] == ("review", {"root": str(repo), "base": "main", "rules": RULES})
    assert "### ganymede-review: Request changes" in capsys.readouterr().out


def test_a_failed_run_is_a_message_not_a_traceback(repo, app, monkeypatch, capsys):
    import ganymede_flow

    class Failing(FakeResult):
        def value(self):
            raise ganymede_flow.RunFailed.__new__(ganymede_flow.RunFailed)

    monkeypatch.setattr(app, "run", lambda flow, **kw: Failing(None))
    (repo / ".ganymede").mkdir()
    (repo / ".ganymede" / "review-rules.json").write_text(json.dumps(RULES), encoding="utf-8")
    assert cli.main(["--root", str(repo), "run", "--base", "main"]) == 3
    assert "did not finish" in capsys.readouterr().err


def test_run_needs_rules_first(repo, app):
    with pytest.raises(SystemExit, match="gmd-review init"):
        cli.main(["--root", str(repo), "run", "--base", "main"])
