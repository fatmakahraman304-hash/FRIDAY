"""Which HTTPS certificates are trusted: the computer's own list and the one the certifi package brings, together.

Windows fetches a root certificate only when a browser needs it, and Python does not ask it to. On a computer that never met the root of some site, that site then
fails with CERTIFICATE_VERIFY_FAILED (the Norwegian weather service did). The computer's own list stays, because a company's or an antivirus's certificate is only
there. What is checked, and how strictly, is the same as ever. Code that trusts one single certificate on purpose makes its own context and is not touched by this.
"""
from __future__ import annotations

import functools
import ssl
import urllib.request


def add_bundled_roots(ctx: ssl.SSLContext) -> bool:
    """certifi's list beside what the context already trusts. False: it has to do without."""
    try:
        from certifi import where
        ctx.load_verify_locations(where())
    except (ImportError, OSError) as exc:        # ssl's own errors are OSErrors
        print(f"[tls] certifi listesi eklenemedi: {type(exc).__name__}")
        return False
    return True


@functools.lru_cache(maxsize=1)
def context() -> ssl.SSLContext:
    """The one the whole app shares."""
    ctx = ssl.create_default_context()
    add_bundled_roots(ctx)
    return ctx


def https_handler() -> urllib.request.HTTPSHandler:
    """For code that builds an opener of its own."""
    return urllib.request.HTTPSHandler(context=context())


def install() -> None:
    """From here on every urlopen that brings no context of its own uses ours."""
    urllib.request.install_opener(urllib.request.build_opener(https_handler()))
