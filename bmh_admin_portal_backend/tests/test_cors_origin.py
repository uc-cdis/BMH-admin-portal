import pytest

from bmh_admin_portal_backend.cors_origin import origin_from_redirect_uri


def test_origin_from_standard_callback_url():
    assert (
        origin_from_redirect_uri("https://portal.example.com/login/callback")
        == "https://portal.example.com"
    )


def test_origin_lowercases_scheme_and_host():
    assert (
        origin_from_redirect_uri("HTTPS://Portal.Example.COM/login/callback")
        == "https://portal.example.com"
    )


def test_origin_drops_default_ports():
    assert (
        origin_from_redirect_uri("https://portal.example.com:443/login/callback")
        == "https://portal.example.com"
    )
    assert (
        origin_from_redirect_uri("http://portal.example.com:80/login/callback")
        == "http://portal.example.com"
    )


def test_origin_keeps_non_default_port():
    assert (
        origin_from_redirect_uri("https://portal.example.com:8443/login/callback")
        == "https://portal.example.com:8443"
    )
    assert (
        origin_from_redirect_uri("http://localhost:3000/login/callback")
        == "http://localhost:3000"
    )


def test_origin_has_no_path_query_fragment_or_trailing_slash():
    assert (
        origin_from_redirect_uri("https://portal.example.com/login/callback/?a=1#frag")
        == "https://portal.example.com"
    )
    assert (
        origin_from_redirect_uri("https://portal.example.com/")
        == "https://portal.example.com"
    )
    assert (
        origin_from_redirect_uri("https://portal.example.com")
        == "https://portal.example.com"
    )


def test_origin_ignores_userinfo():
    assert (
        origin_from_redirect_uri("https://user:pw@portal.example.com/login/callback")
        == "https://portal.example.com"
    )


def test_origin_ipv6_host_keeps_brackets():
    assert (
        origin_from_redirect_uri("http://[::1]:3000/login/callback")
        == "http://[::1]:3000"
    )


@pytest.mark.parametrize(
    "bad",
    [
        "",
        None,
        "   ",
        "*",
        "portal.example.com/login/callback",  # no scheme
        "//portal.example.com/login/callback",  # scheme-relative
        "ftp://portal.example.com/login/callback",  # non-http scheme
        "https:///login/callback",  # no host
        "https://portal.example.com:notaport/login/callback",  # bad port
    ],
)
def test_origin_rejects_invalid_redirect_uri(bad):
    with pytest.raises(ValueError):
        origin_from_redirect_uri(bad)
