"""
Validation script for authentication, roles and rate limiting.

Run from the backend directory:
    python tests/validate_auth.py

Unit checks run offline; the API checks need MongoDB (skipped if unreachable)
and use a throwaway database that is dropped afterwards.
"""

from __future__ import annotations

import io
import sys
import time
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

import jwt  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.core.rate_limit import SlidingWindowLimiter, limiter  # noqa: E402
from app.core.security import (  # noqa: E402
    TokenError,
    check_secret,
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from app.models.user import Role  # noqa: E402

SECRET = "test-secret-" + "x" * 40
SAMPLE_FILE = BACKEND_ROOT.parent / "public" / "samples" / "riverside_supply_catalogue.csv"


def check(condition: bool, label: str) -> None:
    if not condition:
        raise AssertionError(label)


def test_password_hashing() -> None:
    stored = hash_password("correct horse battery")
    check(stored.startswith("scrypt$16384$8$1$"), "scheme and cost stored with the hash")
    check(verify_password("correct horse battery", stored), "right password accepted")
    check(not verify_password("correct horse batterY", stored), "wrong password rejected")
    check(hash_password("same") != hash_password("same"), "random salt per hash")
    check(not verify_password("x", "garbage"), "malformed hash rejected, no exception")
    check(not verify_password("x", "bcrypt$1$2$3$4$5"), "unknown scheme rejected")
    print("PASS password hashing (scrypt, salted, constant-time)")


def test_tokens() -> None:
    settings.jwt_secret = SECRET
    token = create_access_token("a@b.co", "reviewer")
    claims = decode_access_token(token)
    check(claims["sub"] == "a@b.co" and claims["role"] == "reviewer", "claims round-trip")
    expired = create_access_token("a@b.co", "reviewer", minutes=-1)
    try:
        decode_access_token(expired)
        raise AssertionError("expired token accepted")
    except TokenError as exc:
        check("expired" in str(exc).lower(), "expired message")
    forged = jwt.encode({"sub": "a@b.co", "role": "admin", "exp": time.time() + 60}, "other-secret-" + "y" * 40, algorithm="HS256")
    for bad in (forged, token[:-2] + "xx", "not.a.token"):
        try:
            decode_access_token(bad)
            raise AssertionError("bad token accepted")
        except TokenError:
            pass
    unsigned = jwt.encode({"sub": "a@b.co", "role": "admin", "exp": time.time() + 60}, None, algorithm="none")
    try:
        decode_access_token(unsigned)
        raise AssertionError("alg=none token accepted")
    except TokenError:
        pass
    print("PASS JWT: round-trip, expiry, forged signature, tampering, alg=none")


def test_secret_check_and_roles() -> None:
    settings.auth_enabled, settings.jwt_secret = True, "short"
    try:
        check_secret()
        raise AssertionError("weak secret accepted")
    except RuntimeError:
        pass
    settings.jwt_secret = SECRET
    check_secret()
    settings.auth_enabled = False
    check(Role.ADMIN.allows(Role.REVIEWER) and Role.REVIEWER.allows(Role.VIEWER), "role order")
    check(not Role.VIEWER.allows(Role.REVIEWER), "viewer cannot review")
    print("PASS startup secret check and role hierarchy")


def test_rate_limiter() -> None:
    window = SlidingWindowLimiter()
    check([window.hit("k", 2, 60, now=t) for t in (0, 1)] == [None, None], "first two allowed")
    wait = window.hit("k", 2, 60, now=2)
    check(wait is not None and abs(wait - 58) < 1e-9, f"third blocked for 58 s, got {wait}")
    check(window.hit("other", 2, 60, now=2) is None, "keys are independent")
    check(window.hit("k", 2, 60, now=61) is None, "slot frees after the window")
    print("PASS sliding-window rate limiter")


def _mongo_available() -> bool:
    from pymongo import MongoClient

    try:
        MongoClient(settings.mongodb_uri, serverSelectionTimeoutMS=1500).admin.command("ping")
        return True
    except Exception:  # noqa: BLE001
        return False


def test_api_with_mongo() -> None:
    if not _mongo_available():
        print("SKIP API auth checks (MongoDB not reachable)")
        return
    from fastapi.testclient import TestClient
    from pymongo import MongoClient

    from app.api.routes.pipeline import get_row_extractor
    from app.main import app
    from app.models.product import AttributeStatus, Product, ProductAttribute

    def offline_extractor(row, mappings):  # type: ignore[no-untyped-def]
        product = Product()
        product.identity.manufacturer_part_number = str(row.get("Mfr Part #") or "") or None
        product.identity.brand_name = str(row.get("Brand Name") or "") or None
        product.identity.manufacturer_name = str(row.get("Manufacturer") or "") or None
        product.identity.product_name = str(row.get("Item Description") or "") or None
        product.attributes = [ProductAttribute(label="Voltage", raw_value="120 V", status=AttributeStatus.EXTRACTED)]
        return product

    saved = {k: getattr(settings, k) for k in ("auth_enabled", "jwt_secret", "admin_email", "admin_password", "demo_email", "demo_password", "mongodb_database", "rate_limit_runs_per_hour", "allow_signup", "signup_role", "smtp_username", "smtp_password", "frontend_url")}
    settings.mongodb_database = "nexora_auth_test"
    settings.auth_enabled, settings.jwt_secret = True, SECRET
    settings.admin_email, settings.admin_password = "Admin@Example.com", "admin-pass-123"
    settings.demo_email, settings.demo_password = "demo@example.com", "demo-pass-123"
    limiter.reset()
    app.dependency_overrides[get_row_extractor] = lambda: offline_extractor
    try:
        with TestClient(app) as client:
            config = client.get("/api/config").json()
            check(config["auth_enabled"] and config["demo_login"]["email"] == "demo@example.com", "config shows demo login")

            bad = client.post("/api/auth/login", json={"email": "admin@example.com", "password": "nope"})
            unknown = client.post("/api/auth/login", json={"email": "who@example.com", "password": "nope"})
            check(bad.status_code == 401 and unknown.json() == bad.json(), "same 401 for wrong password and unknown email")

            admin = client.post("/api/auth/login", json={"email": "ADMIN@example.com ", "password": "admin-pass-123"}).json()
            check(admin["user"]["role"] == "admin" and "password" not in str(admin), "admin login, email case-insensitive, no hash leaked")
            admin_h = {"Authorization": f"Bearer {admin['access_token']}"}

            created = client.post("/api/auth/users", headers=admin_h, json={"email": "viewer@example.com", "password": "viewer-pass-1", "role": "viewer"})
            check(created.status_code == 201 and created.json()["role"] == "viewer", "admin creates a viewer")
            listed = client.get("/api/auth/users", headers=admin_h).json()
            check({u["email"] for u in listed} >= {"admin@example.com", "demo@example.com", "viewer@example.com"}, "users listed")
            check(all("password_hash" not in u for u in listed), "hashes never returned")

            viewer = client.post("/api/auth/login", json={"email": "viewer@example.com", "password": "viewer-pass-1"}).json()
            viewer_h = {"Authorization": f"Bearer {viewer['access_token']}"}
            demo = client.post("/api/auth/login", json={"email": "demo@example.com", "password": "demo-pass-123"}).json()
            demo_h = {"Authorization": f"Bearer {demo['access_token']}"}
            check(client.get("/api/auth/me", headers=demo_h).json()["role"] == "reviewer", "/me returns the token's user")

            # Self sign-up: new account signs straight in, can never take over an existing one.
            check(config["signup_enabled"] is True, "config shows sign-up open")
            short = client.post("/api/auth/signup", json={"email": "new@example.com", "password": "short"})
            check(short.status_code == 422, "sign-up rejects a password under 8 chars")
            joined = client.post("/api/auth/signup", json={"email": "New@Example.com", "password": "new-pass-123", "role": "admin"})
            check(joined.status_code == 201 and joined.json()["user"]["role"] == "reviewer", "sign-up -> reviewer, client cannot pick admin")
            check(client.get("/api/auth/me", headers={"Authorization": f"Bearer {joined.json()['access_token']}"}).json()["email"] == "new@example.com", "sign-up token works")
            dup = client.post("/api/auth/signup", json={"email": "admin@example.com", "password": "takeover-123"})
            check(dup.status_code == 409, "sign-up with an existing email -> 409")
            check(client.post("/api/auth/login", json={"email": "admin@example.com", "password": "admin-pass-123"}).status_code == 200, "existing password untouched by sign-up")
            settings.allow_signup = False
            check(client.post("/api/auth/signup", json={"email": "late@example.com", "password": "late-pass-123"}).status_code == 403, "sign-up off -> 403")
            settings.allow_signup = True

            # Forgot password: emailed one-time link; same answer for unknown emails.
            from app.services import mailer

            sent: list[tuple[str, str]] = []

            async def fake_send(to, subject, text, html):  # type: ignore[no-untyped-def]
                sent.append((to, text))
                return True

            real_send, mailer.send_email = mailer.send_email, fake_send
            try:
                check(client.post("/api/auth/forgot-password", json={"email": "viewer@example.com"}, headers={"Origin": "http://localhost:8080"}).status_code == 503, "reset 503 until SMTP is set")
                settings.smtp_username, settings.smtp_password = "bot@example.com", "app-password"
                check(client.get("/api/config").json()["password_reset_enabled"] is True, "config shows reset open")
                origin = {"Origin": "http://localhost:8080"}
                check(client.post("/api/auth/forgot-password", json={"email": "viewer@example.com"}, headers={"Origin": "https://evil.example"}).status_code == 400, "reset link never points at an untrusted origin")
                ghost = client.post("/api/auth/forgot-password", json={"email": "ghost@example.com"}, headers=origin)
                real = client.post("/api/auth/forgot-password", json={"email": "Viewer@Example.com"}, headers=origin)
                check(ghost.status_code == real.status_code == 202 and ghost.json() == real.json(), "same 202 for unknown and real email")
                check(len(sent) == 1 and sent[0][0] == "viewer@example.com", "one email, only to the real account")
                link = next(w for w in sent[0][1].split() if "reset-password?token=" in w)
                check(link.startswith("http://localhost:8080/reset-password?token="), "link points at the caller's trusted origin")
                token = link.split("token=")[1]
                stored = MongoClient(settings.mongodb_uri)["nexora_auth_test"]["users"].find_one({"email": "viewer@example.com"})
                check(stored["reset_token_hash"] != token and token not in str(stored), "only the token hash is stored")
                check(client.post("/api/auth/reset-password", json={"token": "x" * 43, "password": "brand-new-123"}).status_code == 400, "wrong token -> 400")
                check(client.post("/api/auth/reset-password", json={"token": token, "password": "short"}).status_code == 422, "short new password -> 422")
                done = client.post("/api/auth/reset-password", json={"token": token, "password": "brand-new-123"})
                check(done.status_code == 200 and done.json()["user"]["email"] == "viewer@example.com", "reset signs in")
                limiter.reset()  # the login limit (10/min) is shared with this test's earlier logins
                check(client.post("/api/auth/login", json={"email": "viewer@example.com", "password": "brand-new-123"}).status_code == 200, "new password works")
                check(client.post("/api/auth/login", json={"email": "viewer@example.com", "password": "viewer-pass-1"}).status_code == 401, "old password stops working")
                check(client.post("/api/auth/reset-password", json={"token": token, "password": "again-pass-123"}).status_code == 400, "link works only once")
                check("reset_token_hash" not in str(client.get("/api/auth/users", headers=admin_h).json()), "reset fields never listed")
            finally:
                mailer.send_email = real_send
                settings.smtp_username = settings.smtp_password = None
                limiter.reset()

            upload = lambda: {"file": (SAMPLE_FILE.name, io.BytesIO(SAMPLE_FILE.read_bytes()), "text/csv")}  # noqa: E731
            check(client.post("/api/pipeline/run", files=upload()).status_code == 401, "anonymous run -> 401")
            check(client.post("/api/pipeline/run", files=upload(), headers=viewer_h).status_code == 403, "viewer run -> 403")
            check(client.post("/api/auth/users", headers=demo_h, json={"email": "x@y.co", "password": "12345678"}).status_code == 403, "reviewer cannot create users")
            check(client.get("/api/auth/me", headers={"Authorization": "Bearer junk"}).status_code == 401, "junk token -> 401")

            run = client.post("/api/pipeline/run", files=upload(), headers=demo_h)
            check(run.status_code == 200, f"reviewer can run: {run.status_code} {run.text[:200]}")
            check(client.get("/api/products").status_code == 200, "reading stays public")

            product_id = next(p["product_id"] for p in client.get("/api/products").json())
            check(client.post(f"/api/products/{product_id}/review", json={"action": "approve"}).status_code == 401, "anonymous review -> 401")
            reviewed = client.post(f"/api/products/{product_id}/review", json={"action": "approve"}, headers=demo_h).json()
            check(reviewed["review"]["reviewed_by"] == "demo@example.com", "audit trail records the reviewer")

            settings.rate_limit_runs_per_hour = 1
            limiter.reset()
            first = client.post("/api/pipeline/run?persist=false", files=upload(), headers=demo_h)
            second = client.post("/api/pipeline/run?persist=false", files=upload(), headers=demo_h)
            check(first.status_code == 200 and second.status_code == 429, "second run in the hour -> 429")
            check(int(second.headers["Retry-After"]) > 3500, "Retry-After header set")
        print("PASS API: login, sign-up, password reset, roles (401/403), audit trail, rate limit, no hash leaks")
    finally:
        app.dependency_overrides.pop(get_row_extractor, None)
        MongoClient(settings.mongodb_uri).drop_database("nexora_auth_test")
        for key, value in saved.items():
            setattr(settings, key, value)
        limiter.reset()


def test_auth_off_keeps_everything_open() -> None:
    from fastapi.testclient import TestClient

    from app.main import app

    settings.auth_enabled = False
    with TestClient(app) as client:
        check(client.post("/api/auth/login", json={"email": "a@b.co", "password": "x"}).status_code == 404, "login 404 when auth is off")
        check(client.get("/api/config").json()["demo_login"] is None, "no demo login shown when auth is off")
    print("PASS auth off: endpoints open, login disabled")


def main() -> None:
    test_password_hashing()
    test_tokens()
    test_secret_check_and_roles()
    test_rate_limiter()
    test_api_with_mongo()
    test_auth_off_keeps_everything_open()
    print("All auth validation checks passed.")


if __name__ == "__main__":
    main()
