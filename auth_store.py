import hashlib
import hmac
import json
import secrets
from datetime import datetime
from pathlib import Path
from typing import Any


BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
USERS_FILE = DATA_DIR / "users.json"
DEFAULT_ADMIN_USERNAME = "sysadmin"
DEFAULT_ADMIN_PASSWORD = "Admin@2026"
SESSION_COOKIE_NAME = "analytics_session"
MANAGE_PERMISSION = "manage"
VIEW_PERMISSION = "view"

_SESSIONS: dict[str, dict[str, Any]] = {}


def _read_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _hash_password(password: str, salt: str) -> str:
    return hashlib.sha256(f"{salt}:{password}".encode("utf-8")).hexdigest()


def _normalize_project_permissions(payload: Any) -> dict[str, str]:
    normalized: dict[str, str] = {}
    if not isinstance(payload, dict):
        return normalized
    for project_id, permission in payload.items():
        normalized_project_id = str(project_id or "").strip()
        normalized_permission = str(permission or "").strip().lower()
        if not normalized_project_id or normalized_permission not in {MANAGE_PERMISSION, VIEW_PERMISSION}:
            continue
        normalized[normalized_project_id] = normalized_permission
    return normalized


def _normalize_users(payload: Any) -> dict[str, list[dict[str, Any]]]:
    users: list[dict[str, Any]] = []
    if isinstance(payload, dict) and isinstance(payload.get("users"), list):
        for item in payload["users"]:
            if not isinstance(item, dict):
                continue
            username = str(item.get("username") or "").strip()
            if not username:
                continue
            role = str(item.get("role") or "project_user").strip() or "project_user"
            users.append(
                {
                    "username": username,
                    "role": role,
                    "enabled": bool(item.get("enabled", True)),
                    "salt": str(item.get("salt") or ""),
                    "password_hash": str(item.get("password_hash") or ""),
                    "password_plain": str(item.get("password_plain") or ""),
                    "project_permissions": _normalize_project_permissions(item.get("project_permissions")),
                    "created_at": str(item.get("created_at") or datetime.now().isoformat(timespec="seconds")),
                }
            )
    return {"users": users}


def load_users() -> dict[str, list[dict[str, Any]]]:
    return _normalize_users(_read_json(USERS_FILE, {"users": []}))


def save_users(payload: dict[str, list[dict[str, Any]]]) -> dict[str, list[dict[str, Any]]]:
    normalized = _normalize_users(payload)
    _write_json(USERS_FILE, normalized)
    return normalized


def ensure_default_admin() -> dict[str, Any]:
    payload = load_users()
    for user in payload["users"]:
        if user["username"] == DEFAULT_ADMIN_USERNAME:
            if not str(user.get("password_plain") or "").strip():
                expected_hash = _hash_password(DEFAULT_ADMIN_PASSWORD, str(user.get("salt") or ""))
                if user.get("password_hash") == expected_hash:
                    user["password_plain"] = DEFAULT_ADMIN_PASSWORD
                    save_users(payload)
            return user

    salt = secrets.token_hex(16)
    user = {
        "username": DEFAULT_ADMIN_USERNAME,
        "role": "system_admin",
        "enabled": True,
        "salt": salt,
        "password_hash": _hash_password(DEFAULT_ADMIN_PASSWORD, salt),
        "password_plain": DEFAULT_ADMIN_PASSWORD,
        "project_permissions": {},
        "created_at": datetime.now().isoformat(timespec="seconds"),
    }
    payload["users"].append(user)
    save_users(payload)
    return user


def _public_user_payload(user: dict[str, Any], include_password: bool = False) -> dict[str, Any]:
    payload = {
        "username": user["username"],
        "role": user["role"],
        "enabled": bool(user.get("enabled", True)),
        "project_permissions": user.get("project_permissions", {}),
        "created_at": user["created_at"],
    }
    if include_password:
        payload["password_plain"] = str(user.get("password_plain") or "")
    return payload


def list_users() -> list[dict[str, Any]]:
    ensure_default_admin()
    return [_public_user_payload(user, include_password=True) for user in load_users()["users"]]


def list_project_members(project_id: str) -> list[dict[str, Any]]:
    ensure_default_admin()
    normalized_project_id = str(project_id or "").strip()
    if not normalized_project_id:
        return []

    members: list[dict[str, Any]] = []
    for user in load_users()["users"]:
        if user.get("role") == "system_admin":
            continue
        permission = _normalize_project_permissions(user.get("project_permissions")).get(normalized_project_id)
        if not permission:
            continue
        members.append(
            {
                "username": user["username"],
                "role": user.get("role", "project_user"),
                "enabled": bool(user.get("enabled", True)),
                "project_permission": permission,
            }
        )
    members.sort(key=lambda item: item["username"])
    return members


def authenticate(username: str, password: str) -> dict[str, Any] | None:
    ensure_default_admin()
    normalized_username = str(username or "").strip()
    raw_password = str(password or "")
    for user in load_users()["users"]:
        if user["username"] != normalized_username:
            continue
        if not bool(user.get("enabled", True)):
            return None
        expected_hash = _hash_password(raw_password, user["salt"])
        if hmac.compare_digest(expected_hash, user["password_hash"]):
            return _public_user_payload(user)
    return None


def create_session(user: dict[str, Any]) -> str:
    session_id = secrets.token_urlsafe(32)
    active_project_id = None
    if user.get("role") != "system_admin":
        accessible_projects = sorted((user.get("project_permissions") or {}).keys())
        active_project_id = accessible_projects[0] if accessible_projects else None
    _SESSIONS[session_id] = {
        "username": user["username"],
        "role": user["role"],
        "project_permissions": dict(user.get("project_permissions", {})),
        "active_project_id": active_project_id,
        "created_at": datetime.now().isoformat(timespec="seconds"),
    }
    return session_id


def get_session_user(session_id: str | None) -> dict[str, Any] | None:
    if not session_id:
        return None
    session = _SESSIONS.get(session_id)
    if not session:
        return None
    matched_user = next((user for user in load_users()["users"] if user["username"] == session.get("username")), None)
    if matched_user is None or not bool(matched_user.get("enabled", True)):
        _SESSIONS.pop(session_id, None)
        return None
    return {
        "username": session["username"],
        "role": session["role"],
        "project_permissions": dict(session.get("project_permissions", {})),
        "active_project_id": session.get("active_project_id"),
        "created_at": session["created_at"],
    }


def destroy_session(session_id: str | None) -> None:
    if session_id:
        _SESSIONS.pop(session_id, None)


def set_session_active_project(session_id: str | None, project_id: str) -> dict[str, Any] | None:
    if not session_id or session_id not in _SESSIONS:
        return None
    _SESSIONS[session_id]["active_project_id"] = str(project_id or "").strip()
    return get_session_user(session_id)


def create_user(username: str, password: str, project_permissions: dict[str, str] | None = None) -> dict[str, Any]:
    ensure_default_admin()
    normalized_username = str(username or "").strip()
    raw_password = str(password or "")
    if not normalized_username:
        raise ValueError("Username is required")
    if not raw_password:
        raise ValueError("Password is required")
    normalized_permissions = _normalize_project_permissions(project_permissions)

    payload = load_users()
    if any(user["username"] == normalized_username for user in payload["users"]):
        raise ValueError("User already exists")

    salt = secrets.token_hex(16)
    user = {
        "username": normalized_username,
        "role": "project_user",
        "enabled": True,
        "salt": salt,
        "password_hash": _hash_password(raw_password, salt),
        "password_plain": raw_password,
        "project_permissions": normalized_permissions,
        "created_at": datetime.now().isoformat(timespec="seconds"),
    }
    payload["users"].append(user)
    save_users(payload)
    return _public_user_payload(user, include_password=True)


def update_user_permissions(username: str, project_permissions: dict[str, str] | None = None) -> dict[str, Any]:
    ensure_default_admin()
    normalized_username = str(username or "").strip()
    if not normalized_username:
        raise ValueError("Username is required")
    if normalized_username == DEFAULT_ADMIN_USERNAME:
        raise ValueError("System admin permissions are fixed")

    normalized_permissions = _normalize_project_permissions(project_permissions)

    payload = load_users()
    for user in payload["users"]:
        if user["username"] != normalized_username:
            continue
        user["project_permissions"] = normalized_permissions
        save_users(payload)
        accessible_projects = sorted(normalized_permissions.keys())
        for session in _SESSIONS.values():
            if session.get("username") != normalized_username:
                continue
            session["project_permissions"] = dict(normalized_permissions)
            current_active_project_id = str(session.get("active_project_id") or "").strip()
            session["active_project_id"] = (
                current_active_project_id
                if current_active_project_id in normalized_permissions
                else (accessible_projects[0] if accessible_projects else None)
            )
        return _public_user_payload(user)
    raise ValueError("User not found")


def update_user_enabled(username: str, enabled: bool) -> dict[str, Any]:
    ensure_default_admin()
    normalized_username = str(username or "").strip()
    if not normalized_username:
        raise ValueError("Username is required")

    payload = load_users()
    for user in payload["users"]:
        if user["username"] != normalized_username:
            continue
        user["enabled"] = bool(enabled)
        save_users(payload)
        for session_id, session in list(_SESSIONS.items()):
            if session.get("username") == normalized_username and not bool(enabled):
                _SESSIONS.pop(session_id, None)
        return _public_user_payload(user)
    raise ValueError("User not found")


def remove_project_from_users(project_id: str) -> None:
    normalized_project_id = str(project_id or "").strip()
    if not normalized_project_id:
        return

    payload = load_users()
    changed = False
    for user in payload["users"]:
        permission_map = _normalize_project_permissions(user.get("project_permissions"))
        if normalized_project_id in permission_map:
            permission_map.pop(normalized_project_id, None)
            user["project_permissions"] = permission_map
            changed = True
    if changed:
        save_users(payload)

    for session in _SESSIONS.values():
        permission_map = _normalize_project_permissions(session.get("project_permissions"))
        if normalized_project_id in permission_map:
            permission_map.pop(normalized_project_id, None)
            session["project_permissions"] = permission_map
        if session.get("active_project_id") == normalized_project_id:
            accessible_projects = sorted(permission_map.keys())
            session["active_project_id"] = accessible_projects[0] if accessible_projects else None


def get_user_permission(user: dict[str, Any] | None, project_id: str) -> str | None:
    if user is None:
        return None
    if user.get("role") == "system_admin":
        return "system_admin"
    return _normalize_project_permissions(user.get("project_permissions")).get(project_id)
