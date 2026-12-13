import pytest

from ganymede_review import license_key
from ganymede_review.license_key import LicenseError, verify


def test_a_valid_key_for_the_repo(signer):
    lic = verify(signer.key(), repo="Owner/Repo", public_keys=signer.public_keys)
    assert (lic.customer, lic.plan, lic.scope) == ("cus_test", "team", ("owner/repo",))


def test_an_organisation_key_covers_its_repos_only(signer):
    key = signer.key(scope=["owner/*"])
    verify(key, repo="owner/anything", public_keys=signer.public_keys)
    with pytest.raises(LicenseError, match="not other/repo"):
        verify(key, repo="other/repo", public_keys=signer.public_keys)


@pytest.mark.parametrize("key, message", [
    (None, "set the GANYMEDE_REVIEW_KEY"),
    ("   ", "set the GANYMEDE_REVIEW_KEY"),
    ("sk-something", "start with gmdr_"),
    ("gmdr_!!.??", "damaged"),
])
def test_missing_or_malformed_keys(signer, key, message):
    with pytest.raises(LicenseError, match=message):
        verify(key, repo="owner/repo", public_keys=signer.public_keys)


def test_expired(signer):
    with pytest.raises(LicenseError, match="expired"):
        verify(signer.key(days=-1), repo="owner/repo", public_keys=signer.public_keys)


def test_a_changed_payload_fails_the_signature(signer):
    key = signer.key()
    other = signer.key(scope=["evil/*"])
    forged = other.split(".")[0] + "." + key.split(".")[1]
    with pytest.raises(LicenseError, match="not valid"):
        verify(forged, repo="evil/repo", public_keys=signer.public_keys)


def test_a_key_from_another_signer_is_refused(signer):
    from conftest import Signer
    with pytest.raises(LicenseError, match="not valid"):
        verify(Signer(kid=signer.kid).key(), repo="owner/repo", public_keys=signer.public_keys)


def test_an_unknown_key_id(signer):
    with pytest.raises(LicenseError, match="not signed by a key this version knows"):
        verify(signer.key(kid="k9"), repo="owner/repo", public_keys=signer.public_keys)


def test_no_repo(signer):
    with pytest.raises(LicenseError, match="which repository"):
        verify(signer.key(), repo=None, public_keys=signer.public_keys)


def test_no_key_is_accepted_until_a_signing_key_is_added(signer):
    # The shipped PUBLIC_KEYS starts empty, so nothing (not even a test key) unlocks it by accident.
    if license_key.PUBLIC_KEYS:
        pytest.skip("a real public key has been added")
    with pytest.raises(LicenseError):
        verify(signer.key(), repo="owner/repo")


@pytest.mark.parametrize("url, repo", [
    ("https://github.com/Owner/Repo.git", "Owner/Repo"),
    ("git@github.com:owner/repo.git", "owner/repo"),
    ("https://github.com/owner/repo", "owner/repo"),
    ("not a url", None),
])
def test_repo_from_url(url, repo):
    assert license_key.repo_from_url(url) == repo


def test_github_actions_names_the_repo(monkeypatch, tmp_path):
    monkeypatch.setenv("GITHUB_REPOSITORY", "owner/repo")
    assert license_key.current_repo(tmp_path) == "owner/repo"
