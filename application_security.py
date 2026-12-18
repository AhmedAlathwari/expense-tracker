import os
import secrets
from datetime import timedelta
from pathlib import Path
from tempfile import NamedTemporaryFile

from flask import abort, request, session

from application_logging import mark_request

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
KEY_LENGTH = 32
CSP = (
    "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; "
    "font-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
)


def load_signing_key(instance_directory):
    path = Path(os.environ.get("EXPENSE_SIGNING_KEY_FILE", instance_directory / "app-signing-key"))
    if not path.exists() and "EXPENSE_SIGNING_KEY_FILE" not in os.environ:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        # Publishing a complete file atomically also handles simultaneous workers.
        with NamedTemporaryFile(dir=path.parent, prefix=".signing-key-", delete=False) as temporary:
            candidate = Path(temporary.name)
            temporary.write(secrets.token_bytes(KEY_LENGTH))
        try:
            os.link(candidate, path)
        except FileExistsError:
            pass
        finally:
            candidate.unlink()
    key = path.read_bytes()
    if len(key) != KEY_LENGTH:
        raise RuntimeError("The application signing key must contain exactly 32 bytes.")
    return key


def csrf_token():
    token = session.get("csrf_token")
    if token is None:
        token = session["csrf_token"] = secrets.token_urlsafe(32)
    return token


def reject_request():
    mark_request("request_rejected", "Request failed a browser security check.")
    abort(403)


def check_request():
    # Keep Flask's normal 400, 404 and 405 responses for requests without a matched route.
    if request.url_rule is None:
        return
    if request.host.partition(":")[0] == "app" and request.endpoint not in {"health", "metrics"}:
        reject_request()
    if request.method in SAFE_METHODS:
        return

    origin = request.headers.get("Origin")
    if request.headers.get("Sec-Fetch-Site") == "cross-site" or (
        origin is not None and origin != request.host_url.rstrip("/")
    ):
        reject_request()

    submitted = request.form.getlist("csrf_token")
    expected = session.get("csrf_token")
    if (
        len(submitted) != 1 or expected is None or not submitted[0].isascii()
        or not secrets.compare_digest(submitted[0], expected)
    ):
        reject_request()


def browser_headers(response):
    response.headers.update({
        "Content-Security-Policy": CSP,
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "DENY",
        "Referrer-Policy": "same-origin",
        "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=()",
    })
    if request.endpoint != "static":
        response.headers["Cache-Control"] = "no-store"
    return response


def configure_request_security(app, instance_directory):
    app.config.update(
        SECRET_KEY=load_signing_key(instance_directory),
        TRUSTED_HOSTS=["localhost", "127.0.0.1", "[::1]", "app"],
        MAX_CONTENT_LENGTH=16 * 1024,
        MAX_FORM_MEMORY_SIZE=16 * 1024,
        MAX_FORM_PARTS=16,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("EXPENSE_SECURE_COOKIES") == "1",
        PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
    )
    app.add_template_global(csrf_token)
    app.before_request(check_request)
    app.after_request(browser_headers)
