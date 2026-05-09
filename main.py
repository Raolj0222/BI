import json
import mimetypes
import os
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from urllib.parse import parse_qs, quote, urlparse

import pandas as pd
from auth_store import (
    DEFAULT_ADMIN_PASSWORD,
    DEFAULT_ADMIN_USERNAME,
    MANAGE_PERMISSION,
    SESSION_COOKIE_NAME,
    authenticate,
    create_user,
    create_session,
    destroy_session,
    ensure_default_admin,
    get_session_user,
    get_user_permission,
    list_project_members,
    list_users,
    remove_project_from_users,
    set_session_active_project,
    update_user_enabled,
    update_user_permissions,
)
from project_store import (
    _read_dashboard_json,
    activate_project,
    create_project,
    delete_project,
    get_active_project_id,
    get_project_settings_payload,
    initialize_project_store,
    list_projects,
    project_paths,
    update_project,
)

DEFAULT_DASHBOARD_REFRESH_MINUTES = 60


BASE_DIR = Path(__file__).resolve().parent
HOME_DIR = BASE_DIR / "home"
ASSETS_DIR = HOME_DIR / "assets"
EVENT_ANALYSIS_DIR = HOME_DIR / "event_analysis"
RETENTION_ANALYSIS_DIR = HOME_DIR / "retention_analysis"
FUNNEL_ANALYSIS_DIR = HOME_DIR / "funnel_analysis"
EVENT_MANAGEMENT_DIR = HOME_DIR / "event_management"
SQL_ANALYSIS_DIR = HOME_DIR / "sql_analysis"
PROJECT_LOGS_DIR = HOME_DIR / "project_logs"
DATA_DIR = BASE_DIR / "data"
LOGIN_HTML_FILE = HOME_DIR / "login.html"
UI_REFERENCE_HTML_FILE = HOME_DIR / "ui灵感参考.html"
SQL_ANALYSIS_HTML_FILE = SQL_ANALYSIS_DIR / "SQL分析看板.html"
PROJECT_LOGS_HTML_FILE = PROJECT_LOGS_DIR / "项目日志.html"
EVENT_MANAGEMENT_HTML_FILE = EVENT_MANAGEMENT_DIR / "\u4e8b\u4ef6\u7ba1\u7406\u770b\u677f.html"
HOME_HTML_FILE = HOME_DIR / "统一分析看板.html"

EVENT_HTML_FILE = EVENT_ANALYSIS_DIR / "事件分析看板.html"
RETENTION_HTML_FILE = RETENTION_ANALYSIS_DIR / "留存分析看板.html"
FUNNEL_HTML_FILE = FUNNEL_ANALYSIS_DIR / "漏斗分析看板.html"

EVENT_API_MODULE_PATH = EVENT_ANALYSIS_DIR / "事件分析接口.py"
EVENT_API_SPEC = spec_from_file_location("event_analysis_api_module", EVENT_API_MODULE_PATH)
EVENT_API_MODULE = module_from_spec(EVENT_API_SPEC)
assert EVENT_API_SPEC and EVENT_API_SPEC.loader
EVENT_API_SPEC.loader.exec_module(EVENT_API_MODULE)
EventAnalysisAPI = EVENT_API_MODULE.EventAnalysisAPI

RETENTION_API_MODULE_PATH = RETENTION_ANALYSIS_DIR / "留存分析接口.py"
RETENTION_API_SPEC = spec_from_file_location("retention_analysis_api_module", RETENTION_API_MODULE_PATH)
RETENTION_API_MODULE = module_from_spec(RETENTION_API_SPEC)
assert RETENTION_API_SPEC and RETENTION_API_SPEC.loader
RETENTION_API_SPEC.loader.exec_module(RETENTION_API_MODULE)
RetentionAnalysisAPI = RETENTION_API_MODULE.RetentionAnalysisAPI

FUNNEL_API_MODULE_PATH = FUNNEL_ANALYSIS_DIR / "漏斗分析接口.py"
FUNNEL_API_SPEC = spec_from_file_location("funnel_analysis_api_module", FUNNEL_API_MODULE_PATH)
FUNNEL_API_MODULE = module_from_spec(FUNNEL_API_SPEC)
assert FUNNEL_API_SPEC and FUNNEL_API_SPEC.loader
FUNNEL_API_SPEC.loader.exec_module(FUNNEL_API_MODULE)
FunnelAnalysisAPI = FUNNEL_API_MODULE.FunnelAnalysisAPI

EVENT_MANAGEMENT_API_MODULE_PATH = EVENT_MANAGEMENT_DIR / "\u4e8b\u4ef6\u7ba1\u7406\u63a5\u53e3.py"
EVENT_MANAGEMENT_API_SPEC = spec_from_file_location("event_management_api_module", EVENT_MANAGEMENT_API_MODULE_PATH)
EVENT_MANAGEMENT_API_MODULE = module_from_spec(EVENT_MANAGEMENT_API_SPEC)
assert EVENT_MANAGEMENT_API_SPEC and EVENT_MANAGEMENT_API_SPEC.loader
EVENT_MANAGEMENT_API_SPEC.loader.exec_module(EVENT_MANAGEMENT_API_MODULE)
EventManagementAPI = EVENT_MANAGEMENT_API_MODULE.EventManagementAPI

SQL_ANALYSIS_API_MODULE_PATH = SQL_ANALYSIS_DIR / "SQL分析接口.py"
SQL_ANALYSIS_API_SPEC = spec_from_file_location("sql_analysis_api_module", SQL_ANALYSIS_API_MODULE_PATH)
SQL_ANALYSIS_API_MODULE = module_from_spec(SQL_ANALYSIS_API_SPEC)
assert SQL_ANALYSIS_API_SPEC and SQL_ANALYSIS_API_SPEC.loader
SQL_ANALYSIS_API_SPEC.loader.exec_module(SQL_ANALYSIS_API_MODULE)
SQLAnalysisAPI = SQL_ANALYSIS_API_MODULE.SQLAnalysisAPI

DB_CONNECTOR_MODULE_PATH = HOME_DIR / "数据库连接.py"
DB_CONNECTOR_SPEC = spec_from_file_location("db_connector_module", DB_CONNECTOR_MODULE_PATH)
DB_CONNECTOR_MODULE = module_from_spec(DB_CONNECTOR_SPEC)
assert DB_CONNECTOR_SPEC and DB_CONNECTOR_SPEC.loader
DB_CONNECTOR_SPEC.loader.exec_module(DB_CONNECTOR_MODULE)
validate_db_connection = DB_CONNECTOR_MODULE.validate_db_connection

event_api = EventAnalysisAPI()
retention_api = RetentionAnalysisAPI()
funnel_api = FunnelAnalysisAPI()
event_management_api = EventManagementAPI()
sql_analysis_api = SQLAnalysisAPI()
dashboard_state_lock = threading.Lock()
initialize_project_store()
ensure_default_admin()


def current_dashboard_paths() -> dict[str, Path]:
    return project_paths()


def clear_all_analysis_caches() -> None:
    for api in (event_api, retention_api, funnel_api, event_management_api, sql_analysis_api):
        clear_method = getattr(api, "clear_caches", None)
        if callable(clear_method):
            clear_method()


def parse_cookie_header(cookie_header: str | None) -> dict[str, str]:
    cookies: dict[str, str] = {}
    if not cookie_header:
        return cookies
    for item in cookie_header.split(";"):
        if "=" not in item:
            continue
        key, value = item.split("=", 1)
        cookies[key.strip()] = value.strip()
    return cookies


def has_manage_permission(user: dict | None, project_id: str) -> bool:
    permission = get_user_permission(user, project_id)
    return permission in {"system_admin", MANAGE_PERMISSION}


def normalize_datetime(value: str | None) -> str | None:
    if not value:
        return None
    normalized = value.strip().replace("T", " ")
    if len(normalized) == 16:
        normalized = f"{normalized}:00"
    return normalized


def to_json_bytes(payload: object) -> bytes:
    return json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")


def dataframe_to_records(df: pd.DataFrame) -> list[dict]:
    return df.to_dict(orient="records")


def parse_json_query_param(params: dict[str, list[str]], key: str) -> object | None:
    raw_value = params.get(key, [None])[0]
    return parse_json_value(raw_value)


def parse_json_value(raw_value: str | None) -> object | None:
    if not raw_value:
        return None
    try:
        return json.loads(raw_value)
    except json.JSONDecodeError:
        return None


def default_dashboard_state() -> dict:
    board_id = "board_default"
    return {
        "boards": [
            {
                "id": board_id,
                "name": "\u9ed8\u8ba4\u770b\u677f",
                "widgets": [],
                "created_at": "1970-01-01T00:00:00",
                "user_filter_group": {"logic": "and", "conditions": []},
                "visibility": {"mode": "all", "usernames": []},
            }
        ],
        "activeBoardId": board_id,
        "refresh_interval_minutes": DEFAULT_DASHBOARD_REFRESH_MINUTES,
    }


def empty_dashboard_state(
    *,
    refresh_interval_minutes: int = DEFAULT_DASHBOARD_REFRESH_MINUTES,
    reason: str = "",
) -> dict:
    return {
        "boards": [],
        "activeBoardId": "",
        "refresh_interval_minutes": refresh_interval_minutes,
        "allow_empty": True,
        "empty_state_reason": reason,
    }


def normalize_board_name(value: object) -> str:
    return str(value or "").strip()


def normalize_dashboard_user_filter_group(value: object) -> dict:
    if not isinstance(value, dict):
        return {"logic": "and", "conditions": []}

    conditions: list[dict] = []
    raw_conditions = value.get("conditions")
    if isinstance(raw_conditions, list):
        for index, condition in enumerate(raw_conditions):
            if not isinstance(condition, dict):
                continue
            conditions.append(
                {
                    "id": str(condition.get("id") or f"filter_{index}"),
                    "source": "user",
                    "field": str(condition.get("field") or condition.get("col_name") or ""),
                    "operator": str(condition.get("operator") or "="),
                    "value": "" if condition.get("value") is None else str(condition.get("value")),
                }
            )

    return {
        "logic": "or" if value.get("logic") == "or" else "and",
        "conditions": conditions,
    }


def normalize_board_visibility(value: object) -> dict:
    if not isinstance(value, dict):
        return {"mode": "all", "usernames": []}

    usernames: list[str] = []
    raw_usernames = value.get("usernames")
    if isinstance(raw_usernames, list):
        seen: set[str] = set()
        for username in raw_usernames:
            normalized_username = str(username or "").strip()
            if not normalized_username or normalized_username in seen:
                continue
            seen.add(normalized_username)
            usernames.append(normalized_username)

    return {
        "mode": "specific" if str(value.get("mode") or "").strip().lower() == "specific" else "all",
        "usernames": usernames,
    }


def collapse_duplicate_empty_boards(boards: list[dict], active_board_id: str) -> tuple[list[dict], str]:
    kept_boards: list[dict] = []
    name_to_index: dict[str, int] = {}
    next_active_board_id = active_board_id

    for board in boards:
        board_name_key = normalize_board_name(board.get("name")).casefold()
        widgets = board.get("widgets")
        widget_count = len(widgets) if isinstance(widgets, list) else 0

        if board_name_key and board_name_key in name_to_index:
            kept_index = name_to_index[board_name_key]
            kept_board = kept_boards[kept_index]
            kept_widget_count = len(kept_board.get("widgets", []))

            # Auto-clean duplicate boards when the later one is empty, or replace an
            # earlier empty placeholder with a later board that already contains widgets.
            if widget_count == 0:
                if next_active_board_id == board["id"]:
                    next_active_board_id = kept_board["id"]
                continue
            if kept_widget_count == 0:
                if next_active_board_id == kept_board["id"]:
                    next_active_board_id = board["id"]
                kept_boards[kept_index] = board
                continue

        name_to_index[board_name_key] = len(kept_boards)
        kept_boards.append(board)

    return kept_boards, next_active_board_id


def normalize_dashboard_state(payload: object) -> dict:
    if not isinstance(payload, dict):
        return default_dashboard_state()

    boards = payload.get("boards")
    if not isinstance(boards, list) or not boards:
        return default_dashboard_state()

    normalized_boards: list[dict] = []
    for index, board in enumerate(boards):
        if not isinstance(board, dict):
            continue
        board_id = str(board.get("id") or f"board_{index}")
        board_name = str(board.get("name") or f"\u770b\u677f {index + 1}")
        widgets = board.get("widgets")
        normalized_boards.append(
            {
                "id": board_id,
                "name": board_name,
                "widgets": widgets if isinstance(widgets, list) else [],
                "created_at": str(board.get("created_at") or ""),
                "user_filter_group": normalize_dashboard_user_filter_group(board.get("user_filter_group")),
                "visibility": normalize_board_visibility(board.get("visibility")),
            }
        )

    if not normalized_boards:
        return default_dashboard_state()

    active_board_id = str(payload.get("activeBoardId") or normalized_boards[0]["id"])
    normalized_boards, active_board_id = collapse_duplicate_empty_boards(normalized_boards, active_board_id)
    if not any(board["id"] == active_board_id for board in normalized_boards):
        active_board_id = normalized_boards[0]["id"]
    refresh_interval_minutes = payload.get("refresh_interval_minutes", DEFAULT_DASHBOARD_REFRESH_MINUTES)
    try:
        refresh_interval_minutes = max(1, int(refresh_interval_minutes))
    except (TypeError, ValueError):
        refresh_interval_minutes = DEFAULT_DASHBOARD_REFRESH_MINUTES

    return {
        "boards": normalized_boards,
        "activeBoardId": active_board_id,
        "refresh_interval_minutes": refresh_interval_minutes,
    }


def board_file_path(board_id: str, boards_dir: Path | None = None) -> Path:
    safe_board_id = "".join(char for char in str(board_id) if char.isalnum() or char in {"_", "-"})
    if not safe_board_id:
        safe_board_id = "board_default"
    target_dir = boards_dir or current_dashboard_paths()["dashboard_boards_dir"]
    return target_dir / f"{safe_board_id}.json"


def write_dashboard_files(state: dict) -> None:
    paths = current_dashboard_paths()
    dashboard_boards_dir = paths["dashboard_boards_dir"]
    dashboard_manifest_file = paths["dashboard_manifest_file"]
    dashboard_boards_dir.mkdir(parents=True, exist_ok=True)

    board_ids_in_state: set[str] = set()
    manifest_boards: list[dict] = []
    for board in state["boards"]:
        board_ids_in_state.add(board["id"])
        board_payload = {
            "id": board["id"],
            "name": board["name"],
            "widgets": board["widgets"],
            "created_at": board["created_at"],
            "user_filter_group": board.get("user_filter_group", {"logic": "and", "conditions": []}),
            "visibility": board.get("visibility", {"mode": "all", "usernames": []}),
        }
        board_file_path(board["id"], dashboard_boards_dir).write_text(
            json.dumps(board_payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        manifest_boards.append(
            {
                "id": board["id"],
                "name": board["name"],
                "created_at": board["created_at"],
                "user_filter_group": board.get("user_filter_group", {"logic": "and", "conditions": []}),
                "visibility": board.get("visibility", {"mode": "all", "usernames": []}),
            }
        )

    for existing_file in dashboard_boards_dir.glob("*.json"):
        if existing_file.stem not in board_ids_in_state:
            existing_file.unlink(missing_ok=True)

    dashboard_manifest_file.write_text(
        json.dumps(
            {
                "activeBoardId": state["activeBoardId"],
                "boards": manifest_boards,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )


def read_dashboard_files() -> dict | None:
    paths = current_dashboard_paths()
    dashboard_manifest_file = paths["dashboard_manifest_file"]
    dashboard_boards_dir = paths["dashboard_boards_dir"]
    dashboard_state_file = paths["dashboard_state_file"]
    if not dashboard_manifest_file.exists():
        return None

    try:
        manifest = json.loads(dashboard_manifest_file.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None

    boards_meta = manifest.get("boards")
    if not isinstance(boards_meta, list) or not boards_meta:
        return None

    boards: list[dict] = []
    for index, board_meta in enumerate(boards_meta):
        if not isinstance(board_meta, dict):
            continue
        board_id = str(board_meta.get("id") or f"board_{index}")
        board_path = board_file_path(board_id, dashboard_boards_dir)
        if board_path.exists():
            try:
                board_payload = json.loads(board_path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                board_payload = {}
        else:
            board_payload = {}

        boards.append(
            {
                "id": board_id,
                "name": str(board_payload.get("name") or board_meta.get("name") or f"看板 {index + 1}"),
                "widgets": board_payload.get("widgets") if isinstance(board_payload.get("widgets"), list) else [],
                "created_at": str(board_payload.get("created_at") or board_meta.get("created_at") or ""),
                "user_filter_group": board_payload.get("user_filter_group") or board_meta.get("user_filter_group"),
                "visibility": board_payload.get("visibility") or board_meta.get("visibility"),
            }
        )

    if not boards:
        return None

    dashboard_state_payload = _read_dashboard_json(dashboard_state_file) or {}

    return normalize_dashboard_state(
        {
            "boards": boards,
            "activeBoardId": manifest.get("activeBoardId"),
            "refresh_interval_minutes": dashboard_state_payload.get("refresh_interval_minutes", DEFAULT_DASHBOARD_REFRESH_MINUTES),
        }
    )


def load_dashboard_refresh_settings() -> dict[str, int]:
    state = load_dashboard_state()
    return {
        "refresh_interval_minutes": int(state.get("refresh_interval_minutes", DEFAULT_DASHBOARD_REFRESH_MINUTES) or DEFAULT_DASHBOARD_REFRESH_MINUTES)
    }


def update_dashboard_refresh_settings(refresh_interval_minutes: object) -> dict[str, int]:
    state = load_dashboard_state()
    try:
        normalized_minutes = max(1, int(refresh_interval_minutes))
    except (TypeError, ValueError):
        normalized_minutes = DEFAULT_DASHBOARD_REFRESH_MINUTES
    state["refresh_interval_minutes"] = normalized_minutes
    saved_state = save_dashboard_state(state)
    return {
        "refresh_interval_minutes": int(saved_state.get("refresh_interval_minutes", DEFAULT_DASHBOARD_REFRESH_MINUTES) or DEFAULT_DASHBOARD_REFRESH_MINUTES)
    }


def user_can_access_board(user: dict | None, project_id: str, board: dict) -> bool:
    if has_manage_permission(user, project_id):
        return True

    permission = get_user_permission(user, project_id)
    if permission is None:
        return False

    visibility = normalize_board_visibility(board.get("visibility"))
    if visibility["mode"] != "specific":
        return True

    username = str((user or {}).get("username") or "").strip()
    return bool(username and username in visibility["usernames"])


def filter_dashboard_state_for_user(state: dict, user: dict | None, project_id: str) -> dict:
    if has_manage_permission(user, project_id):
        return normalize_dashboard_state(state)

    normalized_state = normalize_dashboard_state(state)
    visible_boards = [
        board
        for board in normalized_state.get("boards", [])
        if isinstance(board, dict) and user_can_access_board(user, project_id, board)
    ]
    if not visible_boards:
        return empty_dashboard_state(
            refresh_interval_minutes=int(
                normalized_state.get("refresh_interval_minutes", DEFAULT_DASHBOARD_REFRESH_MINUTES)
                or DEFAULT_DASHBOARD_REFRESH_MINUTES
            ),
            reason="no_board_access",
        )

    active_board_id = str(normalized_state.get("activeBoardId") or "")
    if not any(board["id"] == active_board_id for board in visible_boards):
        active_board_id = visible_boards[0]["id"]
    return {
        "boards": visible_boards,
        "activeBoardId": active_board_id,
        "refresh_interval_minutes": int(
            normalized_state.get("refresh_interval_minutes", DEFAULT_DASHBOARD_REFRESH_MINUTES)
            or DEFAULT_DASHBOARD_REFRESH_MINUTES
        ),
    }


def save_dashboard_state(state: object) -> dict:
    normalized = normalize_dashboard_state(state)
    paths = current_dashboard_paths()
    dashboard_state_file = paths["dashboard_state_file"]
    dashboard_state_file.parent.mkdir(parents=True, exist_ok=True)
    with dashboard_state_lock:
        write_dashboard_files(normalized)
        dashboard_state_file.write_text(
            json.dumps(normalized, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    return normalized


def load_dashboard_state() -> dict:
    paths = current_dashboard_paths()
    dashboard_state_file = paths["dashboard_state_file"]
    with dashboard_state_lock:
        payload = read_dashboard_files()
        if payload is None:
            if not dashboard_state_file.exists():
                payload = None
            else:
                try:
                    payload = json.loads(dashboard_state_file.read_text(encoding="utf-8"))
                except (json.JSONDecodeError, OSError):
                    payload = None

    state = normalize_dashboard_state(payload)
    if payload != state:
        save_dashboard_state(state)
    return state


class AppHandler(BaseHTTPRequestHandler):
    def current_user(self) -> dict | None:
        cookies = parse_cookie_header(self.headers.get("Cookie"))
        return get_session_user(cookies.get(SESSION_COOKIE_NAME))

    def current_session_id(self) -> str | None:
        cookies = parse_cookie_header(self.headers.get("Cookie"))
        return cookies.get(SESSION_COOKIE_NAME)

    def current_project_id(self) -> str:
        user = self.current_user()
        if user and user.get("role") != "system_admin":
            active_project_id = str(user.get("active_project_id") or "").strip()
            project_permissions = user.get("project_permissions") or {}
            if active_project_id and active_project_id in project_permissions:
                return active_project_id
            accessible_projects = sorted(str(project_id) for project_id in project_permissions.keys() if str(project_id).strip())
            if accessible_projects:
                return accessible_projects[0]
        return get_active_project_id()

    def current_project_permission(self) -> str | None:
        return get_user_permission(self.current_user(), self.current_project_id())

    def is_authenticated(self) -> bool:
        return self.current_user() is not None

    def is_system_admin(self) -> bool:
        return bool(self.current_user() and self.current_user().get("role") == "system_admin")

    def can_manage_current_project(self) -> bool:
        return has_manage_permission(self.current_user(), self.current_project_id())

    def redirect(self, target: str) -> None:
        self.send_response(HTTPStatus.FOUND)
        self.send_header("Location", target)
        self.end_headers()

    def clear_session_cookie(self) -> None:
        cookies = parse_cookie_header(self.headers.get("Cookie"))
        destroy_session(cookies.get(SESSION_COOKIE_NAME))
        self.send_response(HTTPStatus.FOUND)
        self.send_header("Location", "/login")
        self.send_header("Set-Cookie", f"{SESSION_COOKIE_NAME}=; Path=/; HttpOnly; Max-Age=0; SameSite=Lax")
        self.end_headers()

    def require_auth(self, parsed_url) -> bool:
        if parsed_url.path.startswith("/assets/"):
            return True
        if parsed_url.path in {"/login", "/api/login", "/logout"}:
            return True
        if self.is_authenticated():
            return True
        if parsed_url.path.startswith("/api/"):
            self.send_response(HTTPStatus.UNAUTHORIZED)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            payload = to_json_bytes({"error": "unauthorized", "login_url": "/login"})
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return False
        redirect_target = "/login"
        if parsed_url.path and parsed_url.path != "/":
            redirect_target = f"/login?next={quote(parsed_url.path)}"
        self.redirect(redirect_target)
        return False

    def require_system_admin(self) -> bool:
        if self.is_system_admin():
            return True
        self.send_response(HTTPStatus.FORBIDDEN)
        payload = to_json_bytes({"error": "forbidden", "message": "system_admin_required"})
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)
        return False

    def require_project_access(self) -> bool:
        if self.current_project_permission():
            return True
        self.send_response(HTTPStatus.FORBIDDEN)
        payload = to_json_bytes({"error": "forbidden", "message": "project_access_required"})
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)
        return False

    def require_project_manage(self) -> bool:
        if self.can_manage_current_project():
            return True
        self.send_response(HTTPStatus.FORBIDDEN)
        payload = to_json_bytes({"error": "forbidden", "message": "project_manage_required"})
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)
        return False

    def do_GET(self) -> None:
        parsed_url = urlparse(self.path)

        if not self.require_auth(parsed_url):
            return

        if parsed_url.path == "/login":
            if self.is_authenticated():
                self.redirect("/")
                return
            self.serve_html(LOGIN_HTML_FILE)
            return

        if parsed_url.path == "/logout":
            self.clear_session_cookie()
            return

        if parsed_url.path == "/api/dashboard-state":
            self.serve_dashboard_state()
            return

        if parsed_url.path == "/api/dashboard-refresh-settings":
            if not self.require_project_manage():
                return
            self.serve_dashboard_refresh_settings()
            return

        if parsed_url.path == "/api/project-settings":
            if not self.require_system_admin():
                return
            self.serve_project_settings()
            return

        if parsed_url.path == "/api/project-db-validate":
            if not self.require_system_admin():
                return
            self.send_error(HTTPStatus.METHOD_NOT_ALLOWED, "Use POST")
            return

        if parsed_url.path == "/api/users":
            if not self.require_system_admin():
                return
            self.serve_users()
            return

        if parsed_url.path == "/api/session":
            self.serve_session()
            return

        if parsed_url.path.startswith("/assets/"):
            self.serve_asset(parsed_url.path)
            return

        if parsed_url.path == "/":
            self.serve_html(HOME_HTML_FILE)
            return

        if parsed_url.path == "/ui-inspiration":
            self.serve_html(UI_REFERENCE_HTML_FILE)
            return

        if parsed_url.path == "/event-analysis":
            if not self.require_project_manage():
                return
            self.serve_html(EVENT_HTML_FILE)
            return

        if parsed_url.path == "/retention-analysis":
            if not self.require_project_manage():
                return
            self.serve_html(RETENTION_HTML_FILE)
            return

        if parsed_url.path == "/funnel-analysis":
            if not self.require_project_manage():
                return
            self.serve_html(FUNNEL_HTML_FILE)
            return

        if parsed_url.path == "/event-management":
            if not self.require_project_manage():
                return
            self.serve_html(EVENT_MANAGEMENT_HTML_FILE)
            return

        if parsed_url.path == "/sql-analysis":
            if not self.require_project_manage():
                return
            self.serve_html(SQL_ANALYSIS_HTML_FILE)
            return

        if parsed_url.path == "/project-logs":
            if not self.require_project_access():
                return
            self.serve_html(PROJECT_LOGS_HTML_FILE)
            return

        if parsed_url.path == "/api/event-analysis":
            if not self.require_project_access():
                return
            self.serve_event_analysis(parsed_url.query)
            return

        if parsed_url.path == "/api/events-query":
            if not self.require_project_access():
                return
            self.serve_events_query(parsed_url.query)
            return

        if parsed_url.path == "/api/event-options":
            if not self.require_project_access():
                return
            self.serve_event_options(parsed_url.query)
            return

        if parsed_url.path == "/api/retention-event-options":
            if not self.require_project_access():
                return
            self.serve_retention_event_options(parsed_url.query)
            return

        if parsed_url.path == "/api/retention-field-schema":
            if not self.require_project_access():
                return
            self.serve_retention_field_schema(parsed_url.query)
            return

        if parsed_url.path == "/api/retention-query":
            if not self.require_project_access():
                return
            self.serve_retention_query(parsed_url.query)
            return

        if parsed_url.path == "/api/funnel-event-options":
            if not self.require_project_access():
                return
            self.serve_funnel_event_options(parsed_url.query)
            return

        if parsed_url.path == "/api/funnel-field-schema":
            if not self.require_project_access():
                return
            self.serve_funnel_field_schema(parsed_url.query)
            return

        if parsed_url.path == "/api/funnel-query":
            if not self.require_project_access():
                return
            self.serve_funnel_query(parsed_url.query)
            return

        if parsed_url.path == "/api/event-management-events":
            if not self.require_project_access():
                return
            self.serve_event_management_events(parsed_url.query)
            return

        if parsed_url.path == "/api/event-management-schema":
            if not self.require_project_access():
                return
            self.serve_event_management_schema(parsed_url.query)
            return

        if parsed_url.path == "/api/event-management-settings":
            if not self.require_project_manage():
                return
            self.serve_event_management_settings(parsed_url.query)
            return

        if parsed_url.path == "/api/sql-schema":
            if not self.require_project_access():
                return
            self.serve_sql_schema(parsed_url.query)
            return

        if parsed_url.path == "/api/sql-query":
            self.send_error(HTTPStatus.METHOD_NOT_ALLOWED, "Use POST")
            return

        if parsed_url.path == "/api/event-management-display-name":
            self.send_error(HTTPStatus.METHOD_NOT_ALLOWED, "Use POST")
            return

        self.send_error(HTTPStatus.NOT_FOUND, "Not Found")

    def do_POST(self) -> None:
        parsed_url = urlparse(self.path)

        if parsed_url.path == "/api/login":
            self.login()
            return

        if not self.require_auth(parsed_url):
            return

        if parsed_url.path == "/api/dashboard-state":
            if not self.require_project_manage():
                return
            self.update_dashboard_state()
            return

        if parsed_url.path == "/api/dashboard-refresh-settings":
            if not self.require_project_manage():
                return
            self.update_dashboard_refresh_settings()
            return

        if parsed_url.path == "/api/project-settings":
            if not self.require_system_admin():
                return
            self.update_project_settings()
            return

        if parsed_url.path == "/api/project-db-validate":
            if not self.require_system_admin():
                return
            self.validate_project_db()
            return

        if parsed_url.path == "/api/users":
            if not self.require_system_admin():
                return
            self.update_users()
            return

        if parsed_url.path == "/api/session":
            self.update_session()
            return

        if parsed_url.path == "/api/event-management-settings":
            if not self.require_project_manage():
                return
            self.update_event_management_settings()
            return

        if parsed_url.path == "/api/event-management-display-name":
            if not self.require_project_manage():
                return
            self.update_event_management_display_name()
            return

        if parsed_url.path == "/api/sql-query":
            if not self.require_project_access():
                return
            self.run_sql_query()
            return

        self.send_error(HTTPStatus.NOT_FOUND, "Not Found")

    def serve_html(self, html_file: Path) -> None:
        content_text = html_file.read_text(encoding="utf-8")
        theme_href = f'/assets/dashboard-ui.css?v={int((ASSETS_DIR / "dashboard-ui.css").stat().st_mtime)}'
        theme_link = f'<link rel="stylesheet" href="{theme_href}">'
        if "/assets/dashboard-ui.css" not in content_text:
            content_text = content_text.replace("</head>", f"  {theme_link}\n</head>", 1)
        content = content_text.encode("utf-8")
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
        self.send_header("Pragma", "no-cache")
        self.send_header("Expires", "0")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def serve_asset(self, request_path: str) -> None:
        asset_path = (ASSETS_DIR / request_path.removeprefix("/assets/")).resolve()
        if ASSETS_DIR.resolve() not in asset_path.parents and asset_path != ASSETS_DIR.resolve():
            self.send_error(HTTPStatus.FORBIDDEN, "Forbidden")
            return
        if not asset_path.exists() or not asset_path.is_file():
            self.send_error(HTTPStatus.NOT_FOUND, "Not Found")
            return

        content = asset_path.read_bytes()
        content_type, _ = mimetypes.guess_type(str(asset_path))
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type or "application/octet-stream")
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
        self.send_header("Pragma", "no-cache")
        self.send_header("Expires", "0")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def serve_event_analysis(self, query: str) -> None:
        params = parse_qs(query)
        result_df = event_api.handle(
            "事件分析",
            event=params.get("event", [None])[0],
            start_time=normalize_datetime(params.get("start_time", [None])[0]),
            end_time=normalize_datetime(params.get("end_time", [None])[0]),
            filter_column=params.get("filter_column", [None])[0],
            filter_operator=params.get("filter_operator", [None])[0],
            filter_value=params.get("filter_value", [None])[0],
            filter_group=parse_json_query_param(params, "filter_group"),
            user_filter_group=parse_json_query_param(params, "user_filter_group"),
        )
        self.send_json_response(dataframe_to_records(result_df))

    def serve_events_query(self, query: str) -> None:
        params = parse_qs(query)
        agg_column = params.get("agg_column", [None])[0]
        agg_method = params.get("agg_method", [None])[0]
        if not agg_column or not agg_method:
            self.send_error(HTTPStatus.BAD_REQUEST, "agg_column and agg_method are required")
            return

        result_df = event_api.handle(
            "筛选数据",
            event=params.get("event", [None])[0],
            start_time=normalize_datetime(params.get("start_time", [None])[0]),
            end_time=normalize_datetime(params.get("end_time", [None])[0]),
            agg_column=agg_column,
            agg_method=agg_method,
            group_by=params.get("group_by", ["event_date"])[0],
            filter_column=params.get("filter_column", [None])[0],
            filter_operator=params.get("filter_operator", [None])[0],
            filter_value=params.get("filter_value", [None])[0],
            filter_group=parse_json_query_param(params, "filter_group"),
            user_filter_group=parse_json_query_param(params, "user_filter_group"),
        )
        self.send_json_response(dataframe_to_records(result_df))

    def serve_event_options(self, query: str) -> None:
        params = parse_qs(query)
        result = event_api.handle(
            "事件列表",
            start_time=normalize_datetime(params.get("start_time", [None])[0]),
            end_time=normalize_datetime(params.get("end_time", [None])[0]),
        )
        self.send_json_response(result)

    def serve_retention_event_options(self, query: str) -> None:
        params = parse_qs(query)
        result = retention_api.handle(
            "事件列表",
            start_time=normalize_datetime(params.get("start_time", [None])[0]),
            end_time=normalize_datetime(params.get("end_time", [None])[0]),
        )
        self.send_json_response(result)

    def serve_retention_field_schema(self, query: str) -> None:
        params = parse_qs(query)
        result_df = retention_api.handle(
            "字段列表",
            event=params.get("event", [None])[0],
            start_time=normalize_datetime(params.get("start_time", [None])[0]),
            end_time=normalize_datetime(params.get("end_time", [None])[0]),
            filter_column=params.get("filter_column", [None])[0],
            filter_operator=params.get("filter_operator", [None])[0],
            filter_value=params.get("filter_value", [None])[0],
        )
        self.send_json_response(dataframe_to_records(result_df))

    def serve_retention_query(self, query: str) -> None:
        params = parse_qs(query)
        start_event = params.get("start_event", [None])[0]
        end_event = params.get("end_event", [None])[0]
        if not start_event or not end_event:
            self.send_error(HTTPStatus.BAD_REQUEST, "start_event and end_event are required")
            return

        result_df = retention_api.handle(
            "留存分析",
            start_event=start_event,
            end_event=end_event,
            start_time=normalize_datetime(params.get("start_time", [None])[0]),
            end_time=normalize_datetime(params.get("end_time", [None])[0]),
            max_day=params.get("max_day", ["30"])[0],
            start_filter_column=params.get("start_filter_column", [None])[0],
            start_filter_operator=params.get("start_filter_operator", [None])[0],
            start_filter_value=params.get("start_filter_value", [None])[0],
            end_filter_column=params.get("end_filter_column", [None])[0],
            end_filter_operator=params.get("end_filter_operator", [None])[0],
            end_filter_value=params.get("end_filter_value", [None])[0],
            start_filter_group=parse_json_query_param(params, "start_filter_group"),
            end_filter_group=parse_json_query_param(params, "end_filter_group"),
            user_filter_group=parse_json_query_param(params, "user_filter_group"),
        )
        self.send_json_response(dataframe_to_records(result_df))

    def serve_funnel_event_options(self, query: str) -> None:
        params = parse_qs(query)
        result = funnel_api.handle(
            "事件列表",
            start_time=normalize_datetime(params.get("start_time", [None])[0]),
            end_time=normalize_datetime(params.get("end_time", [None])[0]),
        )
        self.send_json_response(result)

    def serve_funnel_field_schema(self, query: str) -> None:
        params = parse_qs(query)
        result_df = funnel_api.handle(
            "字段列表",
            event=params.get("event", [None])[0],
            start_time=normalize_datetime(params.get("start_time", [None])[0]),
            end_time=normalize_datetime(params.get("end_time", [None])[0]),
            filter_column=params.get("filter_column", [None])[0],
            filter_operator=params.get("filter_operator", [None])[0],
            filter_value=params.get("filter_value", [None])[0],
        )
        self.send_json_response(dataframe_to_records(result_df))

    def serve_funnel_query(self, query: str) -> None:
        params = parse_qs(query)
        step_events = params.get("step_event", [])
        step_names = params.get("step_name", [])
        step_filter_columns = params.get("step_filter_column", [])
        step_filter_operators = params.get("step_filter_operator", [])
        step_filter_values = params.get("step_filter_value", [])
        step_filter_groups = params.get("step_filter_group", [])
        steps = []

        for index, event_name in enumerate(step_events):
            steps.append(
                {
                    "step_name": step_names[index] if index < len(step_names) else f"步骤{index + 1}",
                    "event": event_name,
                    "filter_column": step_filter_columns[index] if index < len(step_filter_columns) else "",
                    "filter_operator": step_filter_operators[index] if index < len(step_filter_operators) else "=",
                    "filter_value": step_filter_values[index] if index < len(step_filter_values) else "",
                    "filter_group": parse_json_value(step_filter_groups[index] if index < len(step_filter_groups) else None),
                }
            )

        result = funnel_api.handle(
            "漏斗分析",
            steps=steps,
            start_time=normalize_datetime(params.get("start_time", [None])[0]),
            end_time=normalize_datetime(params.get("end_time", [None])[0]),
            window_value=params.get("window_value", ["7"])[0],
            window_unit=params.get("window_unit", ["day"])[0],
            user_filter_group=parse_json_query_param(params, "user_filter_group"),
        )
        self.send_json_response(result)

    def serve_event_management_events(self, query: str) -> None:
        params = parse_qs(query)
        result = event_management_api.handle(
            "\u4e8b\u4ef6\u5217\u8868",
            start_time=normalize_datetime(params.get("start_time", [None])[0]),
            end_time=normalize_datetime(params.get("end_time", [None])[0]),
            force_refresh=params.get("refresh", ["0"])[0] == "1",
        )
        self.send_json_response(result)

    def serve_event_management_schema(self, query: str) -> None:
        params = parse_qs(query)
        source = str(params.get("source", ["events"])[0] or "events").strip().lower()
        if source == "users":
            result_df = event_management_api.handle(
                "\u7528\u6237\u5c5e\u6027\u5217\u8868",
                force_refresh=params.get("refresh", ["0"])[0] == "1",
            )
        else:
            result_df = event_management_api.handle(
                "\u4e8b\u4ef6\u5c5e\u6027\u5217\u8868",
                event=params.get("event", [None])[0],
                start_time=normalize_datetime(params.get("start_time", [None])[0]),
                end_time=normalize_datetime(params.get("end_time", [None])[0]),
                force_refresh=params.get("refresh", ["0"])[0] == "1",
            )
        self.send_json_response(dataframe_to_records(result_df))

    def serve_event_management_settings(self, query: str) -> None:
        params = parse_qs(query)
        result = event_management_api.handle(
            "\u4e8b\u4ef6\u76ee\u5f55\u4fe1\u606f",
            force_refresh=params.get("refresh", ["0"])[0] == "1",
        )
        self.send_json_response(result)

    def serve_sql_schema(self, query: str) -> None:
        params = parse_qs(query)
        result_df = sql_analysis_api.handle(
            "表结构",
            table_name=params.get("table", ["events"])[0],
            force_refresh=params.get("refresh", ["0"])[0] == "1",
        )
        self.send_json_response(dataframe_to_records(result_df))

    def update_event_management_settings(self) -> None:
        content_length = int(self.headers.get("Content-Length", "0") or "0")
        raw_body = self.rfile.read(content_length) if content_length > 0 else b"{}"

        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self.send_error(HTTPStatus.BAD_REQUEST, "Invalid JSON payload")
            return

        refresh_interval_minutes = payload.get("refresh_interval_minutes", 60)
        result = event_management_api.handle(
            "\u4e8b\u4ef6\u76ee\u5f55\u8bbe\u7f6e",
            refresh_interval_minutes=refresh_interval_minutes,
        )
        self.send_json_response(result)

    def update_event_management_display_name(self) -> None:
        content_length = int(self.headers.get("Content-Length", "0") or "0")
        raw_body = self.rfile.read(content_length) if content_length > 0 else b"{}"

        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self.send_error(HTTPStatus.BAD_REQUEST, "Invalid JSON payload")
            return

        result = event_management_api.handle(
            "\u66f4\u65b0\u663e\u793a\u540d",
            target_type=payload.get("target_type", ""),
            event=payload.get("event", ""),
            col_name=payload.get("col_name"),
            display_name=payload.get("display_name", ""),
        )
        self.send_json_response(result)

    def run_sql_query(self) -> None:
        content_length = int(self.headers.get("Content-Length", "0") or "0")
        raw_body = self.rfile.read(content_length) if content_length > 0 else b"{}"

        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self.send_error(HTTPStatus.BAD_REQUEST, "Invalid JSON payload")
            return

        try:
            result_df = sql_analysis_api.handle(
                "执行SQL",
                sql=payload.get("sql", ""),
                force_refresh=bool(payload.get("refresh")),
                user_filter_group=payload.get("user_filter_group"),
            )
        except ValueError as error:
            self.send_error(HTTPStatus.BAD_REQUEST, str(error))
            return
        except Exception as error:
            self.send_error(HTTPStatus.BAD_REQUEST, str(error))
            return

        self.send_json_response(
            {
                "columns": result_df.columns.tolist(),
                "rows": dataframe_to_records(result_df),
            }
        )

    def serve_dashboard_state(self) -> None:
        if self.current_project_permission():
            self.send_json_response(
                filter_dashboard_state_for_user(
                    load_dashboard_state(),
                    self.current_user(),
                    self.current_project_id(),
                )
            )
            return
        self.send_json_response(empty_dashboard_state(reason="no_project_access"))

    def update_dashboard_state(self) -> None:
        content_length = int(self.headers.get("Content-Length", "0") or "0")
        raw_body = self.rfile.read(content_length) if content_length > 0 else b"{}"

        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self.send_error(HTTPStatus.BAD_REQUEST, "Invalid JSON payload")
            return

        state = save_dashboard_state(payload)
        self.send_json_response(state)

    def serve_dashboard_refresh_settings(self) -> None:
        self.send_json_response(load_dashboard_refresh_settings())

    def update_dashboard_refresh_settings(self) -> None:
        content_length = int(self.headers.get("Content-Length", "0") or "0")
        raw_body = self.rfile.read(content_length) if content_length > 0 else b"{}"

        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self.send_error(HTTPStatus.BAD_REQUEST, "Invalid JSON payload")
            return

        settings = update_dashboard_refresh_settings(payload.get("refresh_interval_minutes", DEFAULT_DASHBOARD_REFRESH_MINUTES))
        self.send_json_response(settings)

    def serve_project_settings(self) -> None:
        self.send_json_response(
            {
                **get_project_settings_payload(),
                "current_user": self.current_user(),
                "current_project_permission": self.current_project_permission(),
            }
        )

    def serve_session(self) -> None:
        user = self.current_user()
        all_projects = list_projects()
        current_project_id = self.current_project_id()
        if (user or {}).get("role") == "system_admin":
            accessible_projects = [
                {"id": item["id"], "name": item["name"], "permission": "system_admin"}
                for item in all_projects
            ]
        else:
            permission_map = (user or {}).get("project_permissions", {})
            accessible_projects = [
                {"id": item["id"], "name": item["name"], "permission": permission_map[item["id"]]}
                for item in all_projects
                if item["id"] in permission_map
            ]
        self.send_json_response(
            {
                "current_user": user,
                "active_project_id": current_project_id,
                "current_project_permission": self.current_project_permission(),
                "accessible_projects": accessible_projects,
                "current_project_members": list_project_members(current_project_id) if self.can_manage_current_project() else [],
            }
        )

    def serve_users(self) -> None:
        self.send_json_response(
            {
                "current_user": self.current_user(),
                "users": list_users(),
            }
        )

    def update_users(self) -> None:
        content_length = int(self.headers.get("Content-Length", "0") or "0")
        raw_body = self.rfile.read(content_length) if content_length > 0 else b"{}"

        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self.send_error(HTTPStatus.BAD_REQUEST, "Invalid JSON payload")
            return

        action = str(payload.get("action") or "").strip().lower()
        if action == "create":
            try:
                create_user(
                    username=str(payload.get("username") or "").strip(),
                    password=str(payload.get("password") or ""),
                    project_permissions=payload.get("project_permissions") if isinstance(payload.get("project_permissions"), dict) else {},
                )
            except ValueError as error:
                self.send_error(HTTPStatus.BAD_REQUEST, str(error))
                return
        elif action == "update_permissions":
            try:
                update_user_permissions(
                    username=str(payload.get("username") or "").strip(),
                    project_permissions=payload.get("project_permissions") if isinstance(payload.get("project_permissions"), dict) else {},
                )
            except ValueError as error:
                self.send_error(HTTPStatus.BAD_REQUEST, str(error))
                return
        elif action == "update_status":
            try:
                update_user_enabled(
                    username=str(payload.get("username") or "").strip(),
                    enabled=bool(payload.get("enabled", True)),
                )
            except ValueError as error:
                self.send_error(HTTPStatus.BAD_REQUEST, str(error))
                return
        else:
            self.send_error(HTTPStatus.BAD_REQUEST, "Unsupported action")
            return

        self.send_json_response(
            {
                "current_user": self.current_user(),
                "users": list_users(),
            }
        )

    def update_session(self) -> None:
        content_length = int(self.headers.get("Content-Length", "0") or "0")
        raw_body = self.rfile.read(content_length) if content_length > 0 else b"{}"

        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self.send_error(HTTPStatus.BAD_REQUEST, "Invalid JSON payload")
            return

        target_project_id = str(payload.get("project_id") or "").strip()
        if not target_project_id:
            self.send_error(HTTPStatus.BAD_REQUEST, "project_id is required")
            return

        user = self.current_user()
        if user is None:
            self.send_error(HTTPStatus.UNAUTHORIZED, "Unauthorized")
            return

        if user.get("role") == "system_admin":
            try:
                activate_project(target_project_id)
            except ValueError as error:
                self.send_error(HTTPStatus.BAD_REQUEST, str(error))
                return
        else:
            permission_map = user.get("project_permissions") or {}
            if target_project_id not in permission_map:
                self.send_error(HTTPStatus.FORBIDDEN, "project_access_required")
                return
            set_session_active_project(self.current_session_id(), target_project_id)

        clear_all_analysis_caches()
        self.send_json_response(
            {
                "session": {
                    "current_user": self.current_user(),
                    "active_project_id": self.current_project_id(),
                    "current_project_permission": self.current_project_permission(),
                    "current_project_members": list_project_members(self.current_project_id()) if self.can_manage_current_project() else [],
                },
                "dashboard_state": filter_dashboard_state_for_user(
                    load_dashboard_state(),
                    self.current_user(),
                    self.current_project_id(),
                ),
            }
        )

    def update_project_settings(self) -> None:
        content_length = int(self.headers.get("Content-Length", "0") or "0")
        raw_body = self.rfile.read(content_length) if content_length > 0 else b"{}"

        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self.send_error(HTTPStatus.BAD_REQUEST, "Invalid JSON payload")
            return

        action = str(payload.get("action") or "").strip().lower()
        db_config = payload.get("db_config") if isinstance(payload.get("db_config"), dict) else {}
        affected_project_id = str(payload.get("project_id") or "").strip() or None

        try:
            if action == "create":
                created_project = create_project(
                    name=str(payload.get("name") or "").strip(),
                    db_config=db_config,
                    activate=bool(payload.get("activate", True)),
                )
                affected_project_id = created_project["id"]
            elif action == "update":
                updated_project = update_project(
                    project_id=str(payload.get("project_id") or "").strip(),
                    name=str(payload.get("name") or "").strip(),
                    db_config=db_config,
                )
                affected_project_id = updated_project["id"]
            elif action == "activate":
                activated_project = activate_project(str(payload.get("project_id") or "").strip())
                affected_project_id = activated_project["id"]
            elif action == "delete":
                project_id = str(payload.get("project_id") or "").strip()
                delete_project(project_id)
                remove_project_from_users(project_id)
                affected_project_id = project_id
            else:
                self.send_error(HTTPStatus.BAD_REQUEST, "Unsupported action")
                return
        except ValueError as error:
            self.send_error(HTTPStatus.BAD_REQUEST, str(error))
            return

        clear_all_analysis_caches()
        self.send_json_response(
            {
                **get_project_settings_payload(),
                "affected_project_id": affected_project_id,
                "current_user": self.current_user(),
                "current_project_permission": self.current_project_permission(),
                "dashboard_state": load_dashboard_state(),
            }
        )

    def validate_project_db(self) -> None:
        content_length = int(self.headers.get("Content-Length", "0") or "0")
        raw_body = self.rfile.read(content_length) if content_length > 0 else b"{}"

        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self.send_error(HTTPStatus.BAD_REQUEST, "Invalid JSON payload")
            return

        db_config = payload.get("db_config") if isinstance(payload.get("db_config"), dict) else {}
        try:
            result = validate_db_connection(db_config)
        except ValueError as error:
            self.send_response(HTTPStatus.BAD_REQUEST)
            response_payload = to_json_bytes({"ok": False, "message": str(error)})
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(response_payload)))
            self.end_headers()
            self.wfile.write(response_payload)
            return
        except Exception as error:
            self.send_response(HTTPStatus.BAD_REQUEST)
            response_payload = to_json_bytes({"ok": False, "message": str(error)})
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(response_payload)))
            self.end_headers()
            self.wfile.write(response_payload)
            return

        self.send_json_response(result)

    def login(self) -> None:
        content_length = int(self.headers.get("Content-Length", "0") or "0")
        raw_body = self.rfile.read(content_length) if content_length > 0 else b"{}"

        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self.send_error(HTTPStatus.BAD_REQUEST, "Invalid JSON payload")
            return

        user = authenticate(
            username=str(payload.get("username") or "").strip(),
            password=str(payload.get("password") or ""),
        )
        if user is None:
            self.send_response(HTTPStatus.UNAUTHORIZED)
            response_payload = to_json_bytes({"error": "invalid_credentials"})
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(response_payload)))
            self.end_headers()
            self.wfile.write(response_payload)
            return

        session_id = create_session(user)
        response_payload = to_json_bytes(
            {
                "ok": True,
                "user": user,
                "redirect_to": "/",
            }
        )
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Set-Cookie", f"{SESSION_COOKIE_NAME}={session_id}; Path=/; HttpOnly; SameSite=Lax")
        self.send_header("Content-Length", str(len(response_payload)))
        self.end_headers()
        self.wfile.write(response_payload)

    def serve_sql_schema(self, query: str) -> None:
        params = parse_qs(query)
        result_df = sql_analysis_api.handle(
            "表结构",
            table_name=params.get("table", ["events"])[0],
            force_refresh=params.get("refresh", ["0"])[0] == "1",
        )
        self.send_json_response(dataframe_to_records(result_df))

    def run_sql_query(self) -> None:
        content_length = int(self.headers.get("Content-Length", "0") or "0")
        raw_body = self.rfile.read(content_length) if content_length > 0 else b"{}"

        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self.send_error(HTTPStatus.BAD_REQUEST, "Invalid JSON payload")
            return

        try:
            result_df = sql_analysis_api.handle(
                "执行SQL",
                sql=payload.get("sql", ""),
                force_refresh=bool(payload.get("refresh")),
                user_filter_group=payload.get("user_filter_group"),
            )
        except ValueError as error:
            self.send_error(HTTPStatus.BAD_REQUEST, str(error))
            return
        except Exception as error:
            self.send_error(HTTPStatus.BAD_REQUEST, str(error))
            return

        self.send_json_response(
            {
                "columns": result_df.columns.tolist(),
                "rows": dataframe_to_records(result_df),
            }
        )

    def send_json_response(self, payload: object) -> None:
        content = to_json_bytes(payload)
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)


if __name__ == "__main__":
    host = os.getenv("APP_HOST", "127.0.0.1").strip() or "127.0.0.1"
    try:
        port = int(os.getenv("APP_PORT", "8000"))
    except ValueError:
        port = 8000

    server = ThreadingHTTPServer((host, port), AppHandler)
    print(f"Server running at http://{host}:{port}")
    server.serve_forever()
