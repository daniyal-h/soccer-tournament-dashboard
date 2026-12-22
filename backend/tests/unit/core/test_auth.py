import pytest

from app.core import auth
from app.schemas.errors import UnauthorizedError


def test_verify_admin_token_accepts_valid_bearer_token(mocker):
    mocker.patch.object(auth.settings, "ADMIN_TOKEN", "secret-token")

    result = auth.verify_admin_token("Bearer secret-token")

    assert result is None


def test_verify_admin_token_rejects_invalid_token(mocker):
    mocker.patch.object(auth.settings, "ADMIN_TOKEN", "secret-token")

    with pytest.raises(UnauthorizedError, match="^Invalid or missing admin token$"):
        auth.verify_admin_token("Bearer wrong-token")


def test_verify_admin_token_rejects_missing_bearer_prefix(mocker):
    mocker.patch.object(auth.settings, "ADMIN_TOKEN", "secret-token")

    with pytest.raises(UnauthorizedError, match="^Invalid or missing admin token$"):
        auth.verify_admin_token("secret-token")


@pytest.mark.parametrize(
    "authorization",
    [
        "",
        "Bearer ",
        "Bearer",
        "bearer secret-token",
        "Bearer secret-token ",
        " Bearer secret-token",
        "Bearer secret-tokenx",
        "Bearer secret-toke",
        "Basic secret-token",
        "Bearer secret-token\x00",
    ],
)
def test_verify_admin_token_rejects_malformed_tokens(mocker, authorization):
    mocker.patch.object(auth.settings, "ADMIN_TOKEN", "secret-token")

    with pytest.raises(UnauthorizedError, match="^Invalid or missing admin token$"):
        auth.verify_admin_token(authorization)


# Starlette decodes header bytes as latin-1, so a header can hold any of these
@pytest.mark.parametrize("authorization", ["Bearer sécret-token", "Bearer 秘密", "Bearer \xff"])
def test_verify_admin_token_rejects_non_ascii_tokens_without_error(mocker, authorization):
    mocker.patch.object(auth.settings, "ADMIN_TOKEN", "secret-token")

    with pytest.raises(UnauthorizedError, match="^Invalid or missing admin token$"):
        auth.verify_admin_token(authorization)


def test_verify_admin_token_accepts_non_ascii_configured_token(mocker):
    mocker.patch.object(auth.settings, "ADMIN_TOKEN", "sécret")

    assert auth.verify_admin_token("Bearer sécret") is None


def test_verify_admin_token_compares_in_constant_time(mocker):
    mocker.patch.object(auth.settings, "ADMIN_TOKEN", "secret-token")
    compare_digest = mocker.patch.object(auth.secrets, "compare_digest", return_value=True)

    auth.verify_admin_token("Bearer secret-token")

    compare_digest.assert_called_once_with(b"Bearer secret-token", b"Bearer secret-token")
