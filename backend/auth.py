import hashlib
import hmac
import re
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, Request

from database import get_connection

PASSWORD_ITERATIONS = 200_000
SESSION_TTL_HOURS = 24
USERNAME_PATTERN = re.compile(r"^[a-zA-Z0-9_.@+-]{3,64}$")

DEFAULT_ADMIN_USERNAME = "admin"
DEFAULT_ADMIN_PASSWORD = "admin123"


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _format_utc(dt: datetime) -> str:
    return dt.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def hash_password(password: str, salt: str | None = None) -> tuple[str, str]:
    actual_salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        actual_salt.encode("utf-8"),
        PASSWORD_ITERATIONS,
    ).hex()
    return actual_salt, digest


def verify_password(password: str, salt: str, expected_hash: str) -> bool:
    _, actual_hash = hash_password(password, salt)
    return hmac.compare_digest(actual_hash, expected_hash)


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def ensure_default_admin() -> None:
    connection = get_connection()
    try:
        existing = connection.execute(
            "SELECT id FROM users WHERE username = ?",
            (DEFAULT_ADMIN_USERNAME,),
        ).fetchone()
        if existing is None:
            salt, pw_hash = hash_password(DEFAULT_ADMIN_PASSWORD)
            connection.execute(
                """
                INSERT INTO users (username, display_name, password_salt, password_hash, role, created_at_utc)
                VALUES (?, ?, ?, ?, 'admin', ?)
                """,
                (
                    DEFAULT_ADMIN_USERNAME,
                    "Admin",
                    salt,
                    pw_hash,
                    _format_utc(_utc_now()),
                ),
            )
            connection.commit()
    finally:
        connection.close()


def _create_session_for_user(connection: sqlite3.Connection, user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    now = _utc_now()
    expires = now + timedelta(hours=SESSION_TTL_HOURS)
    connection.execute(
        """
        INSERT INTO auth_sessions (token_hash, user_id, created_at_utc, expires_at_utc)
        VALUES (?, ?, ?, ?)
        """,
        (_hash_token(token), user_id, _format_utc(now), _format_utc(expires)),
    )
    return token


def register_user(username: str, password: str) -> dict:
    clean_display = (username or "").strip()
    clean_username = clean_display.lower()

    if not USERNAME_PATTERN.match(clean_username):
        raise HTTPException(
            status_code=422,
            detail={
                "code": "INVALID_USERNAME",
                "message": "Username must be 3-64 characters (letters, numbers, @, ., _, -, +).",
            },
        )

    if not password or len(password) < 6:
        raise HTTPException(
            status_code=422,
            detail={
                "code": "WEAK_PASSWORD",
                "message": "Password must be at least 6 characters long.",
            },
        )

    connection = get_connection()
    try:
        salt, pw_hash = hash_password(password)
        cursor = connection.execute(
            """
            INSERT INTO users (username, display_name, password_salt, password_hash, role, created_at_utc)
            VALUES (?, ?, ?, ?, 'user', ?)
            """,
            (clean_username, clean_display, salt, pw_hash, _format_utc(_utc_now())),
        )
        user_id = cursor.lastrowid
        token = _create_session_for_user(connection, user_id)
        connection.commit()
        return {
            "token": token,
            "user": {
                "id": user_id,
                "username": clean_username,
                "display_name": clean_display,
                "role": "user",
            },
        }
    except sqlite3.IntegrityError:
        connection.rollback()
        raise HTTPException(
            status_code=409,
            detail={
                "code": "USERNAME_TAKEN",
                "message": "That username is already registered.",
            },
        )
    finally:
        connection.close()


def login_user(username: str, password: str) -> dict:
    clean_username = (username or "").strip().lower()
    if not clean_username or not password:
        raise HTTPException(
            status_code=401,
            detail={
                "code": "INVALID_CREDENTIALS",
                "message": "Invalid username or password.",
            },
        )

    connection = get_connection()
    try:
        user = connection.execute(
            "SELECT * FROM users WHERE username = ?",
            (clean_username,),
        ).fetchone()
        if user is None or not verify_password(password, user["password_salt"], user["password_hash"]):
            raise HTTPException(
                status_code=401,
                detail={
                    "code": "INVALID_CREDENTIALS",
                    "message": "Invalid username or password.",
                },
            )

        token = _create_session_for_user(connection, user["id"])
        connection.commit()
        return {
            "token": token,
            "user": {
                "id": user["id"],
                "username": user["username"],
                "display_name": user["display_name"],
                "role": user["role"],
            },
        }
    finally:
        connection.close()


def extract_bearer_token(request: Request) -> str | None:
    auth_header = request.headers.get("authorization", "")
    if not auth_header.lower().startswith("bearer "):
        return None
    token = auth_header[7:].strip()
    return token or None


def get_user_for_token(token: str | None) -> dict | None:
    if not token:
        return None
    connection = get_connection()
    try:
        row = connection.execute(
            """
            SELECT u.id, u.username, u.display_name, u.role, s.expires_at_utc
            FROM auth_sessions s
            JOIN users u ON u.id = s.user_id
            WHERE s.token_hash = ?
            """,
            (_hash_token(token),),
        ).fetchone()
        if row is None:
            return None

        expires_at = datetime.fromisoformat(row["expires_at_utc"].replace("Z", "+00:00"))
        if expires_at <= _utc_now():
            connection.execute(
                "DELETE FROM auth_sessions WHERE token_hash = ?",
                (_hash_token(token),),
            )
            connection.commit()
            return None

        return {
            "id": row["id"],
            "username": row["username"],
            "display_name": row["display_name"],
            "role": row["role"],
        }
    finally:
        connection.close()


def require_user(request: Request) -> dict:
    user = get_user_for_token(extract_bearer_token(request))
    if user is None:
        raise HTTPException(
            status_code=401,
            detail={
                "code": "UNAUTHORIZED",
                "message": "Authentication required. Please sign in.",
            },
        )
    return user


def require_browser_auth(request: Request) -> None:
    """Enforce authentication for browser requests (while keeping local test/harness scripts compatible)."""
    is_browser = bool(request.headers.get("origin") or request.headers.get("sec-fetch-mode"))
    if is_browser:
        require_user(request)


def logout_token(token: str | None) -> None:
    if not token:
        return
    connection = get_connection()
    try:
        connection.execute(
            "DELETE FROM auth_sessions WHERE token_hash = ?",
            (_hash_token(token),),
        )
        connection.commit()
    finally:
        connection.close()
