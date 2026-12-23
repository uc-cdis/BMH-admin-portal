"""Helpers for working out the CORS allowed origin for the backend API.

Kept free of any import of ``bmh_admin_portal_config`` (which is gitignored and
not present in CI) so it can be unit tested on its own.
"""

from urllib.parse import urlparse

_DEFAULT_PORTS = {"http": 80, "https": 443}


def origin_from_redirect_uri(uri: str) -> str:
    """Return the browser ``Origin`` (``scheme://host[:port]``) for the portal.

    The portal's ``auth_redirect_uri`` is its own ``https://<domain>/login/callback``
    URL, so its scheme, host and port are the origin the browser will send when the
    frontend calls this API. Default ports are dropped because browsers omit them
    from the ``Origin`` header, and the match must be exact.

    Raises ``ValueError`` if ``uri`` is empty or is not an absolute http(s) URL. This
    never falls back to a wildcard.
    """
    if not uri or not isinstance(uri, str):
        raise ValueError(
            "auth_redirect_uri must be set to the portal's callback URL "
            "(e.g. https://portal.example.com/login/callback) so the CORS "
            "allowed origin can be derived from it."
        )

    parsed = urlparse(uri.strip())
    scheme = parsed.scheme.lower()
    host = parsed.hostname

    if scheme not in _DEFAULT_PORTS or not host:
        raise ValueError(
            f"auth_redirect_uri {uri!r} must be an absolute http(s) URL with a host "
            "(e.g. https://portal.example.com/login/callback)."
        )

    try:
        port = parsed.port
    except ValueError as e:
        raise ValueError(f"auth_redirect_uri {uri!r} has an invalid port.") from e

    # urlparse().hostname strips the brackets from IPv6 literals; put them back.
    if ":" in host:
        host = f"[{host}]"

    origin = f"{scheme}://{host}"
    if port is not None and port != _DEFAULT_PORTS[scheme]:
        origin += f":{port}"
    return origin
