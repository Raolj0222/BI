import json
import re
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any


BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"
PROJECTS_MANIFEST_FILE = DATA_DIR / "projects_manifest.json"
LEGACY_DASHBOARD_STATE_FILE = DATA_DIR / "dashboard_state.json"
LEGACY_DASHBOARD_MANIFEST_FILE = DATA_DIR / "dashboard_manifest.json"
LEGACY_DASHBOARD_BOARDS_DIR = DATA_DIR / "dashboard_boards"
LEGACY_EVENT_CATALOG_FILE = DATA_DIR / "event_catalog.json"

DEFAULT_PROJECT_ID = "default"
DEFAULT_PROJECT_NAME = "默认项目"
DEFAULT_DB_CONFIG = {
    "host": "45.195.221.91",
    "port": 9030,
    "database": "dev_mania_R2026012616291138703320",
    "username": "root",
    "password": "mili@2024",
}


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


def _project_slug(name: str) -> str:
    normalized = re.sub(r"[^0-9a-zA-Z\u4e00-\u9fff_-]+", "-", str(name or "").strip())
    normalized = re.sub(r"-+", "-", normalized).strip("-").lower()
    return normalized or "project"


def _unique_project_id(base_slug: str, existing_ids: set[str]) -> str:
    if base_slug not in existing_ids:
        return base_slug
    suffix = 2
    while f"{base_slug}-{suffix}" in existing_ids:
        suffix += 1
    return f"{base_slug}-{suffix}"


def default_projects_manifest() -> dict[str, Any]:
    return {
        "activeProjectId": DEFAULT_PROJECT_ID,
        "projects": [
            {
                "id": DEFAULT_PROJECT_ID,
                "name": DEFAULT_PROJECT_NAME,
                "created_at": datetime.now().isoformat(timespec="seconds"),
            }
        ],
    }


def project_dir(project_id: str) -> Path:
    safe_project_id = _project_slug(project_id)
    return PROJECTS_DIR / safe_project_id


def project_db_config_file(project_id: str) -> Path:
    return project_dir(project_id) / "db_config.json"


def project_dashboard_state_file(project_id: str) -> Path:
    return project_dir(project_id) / "dashboard_state.json"


def project_dashboard_manifest_file(project_id: str) -> Path:
    return project_dir(project_id) / "dashboard_manifest.json"


def project_dashboard_boards_dir(project_id: str) -> Path:
    return project_dir(project_id) / "dashboard_boards"


def project_event_catalog_file(project_id: str) -> Path:
    return project_dir(project_id) / "event_catalog.json"


def project_paths(project_id: str | None = None) -> dict[str, Path]:
    current_project_id = project_id or get_active_project_id()
    return {
        "project_dir": project_dir(current_project_id),
        "db_config_file": project_db_config_file(current_project_id),
        "dashboard_state_file": project_dashboard_state_file(current_project_id),
        "dashboard_manifest_file": project_dashboard_manifest_file(current_project_id),
        "dashboard_boards_dir": project_dashboard_boards_dir(current_project_id),
        "event_catalog_file": project_event_catalog_file(current_project_id),
    }


def _normalize_manifest(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        payload = {}

    projects_payload = payload.get("projects")
    normalized_projects: list[dict[str, str]] = []
    seen_ids: set[str] = set()

    if isinstance(projects_payload, list):
        for item in projects_payload:
            if not isinstance(item, dict):
                continue
            raw_id = _project_slug(str(item.get("id") or ""))
            project_id = raw_id or _unique_project_id("project", seen_ids)
            if project_id in seen_ids:
                continue
            project_name = str(item.get("name") or project_id).strip() or project_id
            if project_id == DEFAULT_PROJECT_ID and project_name in {"榛樿椤圭洰", "??????", "榛樿椤圭洰"}:
                project_name = DEFAULT_PROJECT_NAME
            if set(project_name) == {"?"}:
                project_name = DEFAULT_PROJECT_NAME if project_id == DEFAULT_PROJECT_ID else project_id
            normalized_projects.append(
                {
                    "id": project_id,
                    "name": project_name,
                    "created_at": str(item.get("created_at") or datetime.now().isoformat(timespec="seconds")),
                }
            )
            seen_ids.add(project_id)

    if not normalized_projects:
        normalized_projects = default_projects_manifest()["projects"]
        seen_ids = {DEFAULT_PROJECT_ID}

    if DEFAULT_PROJECT_ID not in seen_ids:
        normalized_projects.insert(
            0,
            {
                "id": DEFAULT_PROJECT_ID,
                "name": DEFAULT_PROJECT_NAME,
                "created_at": datetime.now().isoformat(timespec="seconds"),
            },
        )
        seen_ids.add(DEFAULT_PROJECT_ID)

    active_project_id = _project_slug(str(payload.get("activeProjectId") or "")) or DEFAULT_PROJECT_ID
    if active_project_id not in seen_ids:
        active_project_id = DEFAULT_PROJECT_ID

    return {
        "activeProjectId": active_project_id,
        "projects": normalized_projects,
    }


def _copy_if_missing(source: Path, target: Path) -> None:
    if not source.exists() or target.exists():
        return
    if source.is_dir():
        for child in source.glob("**/*"):
            if child.is_dir():
                continue
            relative_path = child.relative_to(source)
            destination = target / relative_path
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(child.read_bytes())
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(source.read_bytes())


def _read_dashboard_json(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return payload if isinstance(payload, dict) else None


def _widget_count_from_dashboard_state(path: Path) -> int:
    payload = _read_dashboard_json(path)
    if not payload:
        return 0
    boards = payload.get("boards")
    if not isinstance(boards, list):
        return 0
    total = 0
    for board in boards:
        if isinstance(board, dict) and isinstance(board.get("widgets"), list):
            total += len(board["widgets"])
    return total


def _widget_count_from_board_dir(path: Path) -> int:
    if not path.exists():
        return 0
    total = 0
    for board_file in path.glob("*.json"):
        payload = _read_dashboard_json(board_file)
        if isinstance(payload, dict) and isinstance(payload.get("widgets"), list):
            total += len(payload["widgets"])
    return total


def _project_widget_count(project_id: str) -> int:
    paths = project_paths(project_id)
    return max(
        _widget_count_from_dashboard_state(paths["dashboard_state_file"]),
        _widget_count_from_board_dir(paths["dashboard_boards_dir"]),
    )


def _is_default_like_project(project: dict[str, Any]) -> bool:
    project_id = str(project.get("id") or "").strip()
    project_name = str(project.get("name") or "").strip()
    if project_id == DEFAULT_PROJECT_ID:
        return True
    return project_name in {DEFAULT_PROJECT_NAME, "榛樿椤圭洰"}


def _cleanup_duplicate_default_projects() -> None:
    manifest = _normalize_manifest(_read_json(PROJECTS_MANIFEST_FILE, default_projects_manifest()))
    projects = manifest.get("projects") if isinstance(manifest.get("projects"), list) else []
    default_like_projects = [project for project in projects if isinstance(project, dict) and _is_default_like_project(project)]
    if len(default_like_projects) <= 1:
        return

    default_entry = next((project for project in default_like_projects if project.get("id") == DEFAULT_PROJECT_ID), None)
    if default_entry is None:
        return

    default_widget_count = _project_widget_count(DEFAULT_PROJECT_ID)
    active_project_id = str(manifest.get("activeProjectId") or DEFAULT_PROJECT_ID)
    changed = False

    for project in default_like_projects:
        project_id = str(project.get("id") or "").strip()
        if project_id == DEFAULT_PROJECT_ID:
            continue
        duplicate_widget_count = _project_widget_count(project_id)
        if duplicate_widget_count > default_widget_count:
            duplicate_paths = project_paths(project_id)
            default_paths = project_paths(DEFAULT_PROJECT_ID)
            _copy_if_missing(duplicate_paths["dashboard_state_file"], default_paths["dashboard_state_file"])
            _copy_if_missing(duplicate_paths["dashboard_manifest_file"], default_paths["dashboard_manifest_file"])
            _copy_if_missing(duplicate_paths["dashboard_boards_dir"], default_paths["dashboard_boards_dir"])
            default_widget_count = duplicate_widget_count

        manifest["projects"] = [item for item in manifest["projects"] if item.get("id") != project_id]
        duplicate_dir = project_dir(project_id)
        if duplicate_dir.exists():
            shutil.rmtree(duplicate_dir, ignore_errors=True)
        if active_project_id == project_id:
            active_project_id = DEFAULT_PROJECT_ID
        changed = True

    if changed:
        manifest["activeProjectId"] = DEFAULT_PROJECT_ID if DEFAULT_PROJECT_ID in {item["id"] for item in manifest["projects"]} else active_project_id
        save_projects_manifest(manifest)


def _restore_default_project_from_legacy_if_needed() -> None:
    default_paths = project_paths(DEFAULT_PROJECT_ID)
    legacy_widget_count = max(
        _widget_count_from_dashboard_state(LEGACY_DASHBOARD_STATE_FILE),
        _widget_count_from_board_dir(LEGACY_DASHBOARD_BOARDS_DIR),
    )
    if legacy_widget_count <= 0:
        return

    project_widget_count = max(
        _widget_count_from_dashboard_state(default_paths["dashboard_state_file"]),
        _widget_count_from_board_dir(default_paths["dashboard_boards_dir"]),
    )
    if project_widget_count >= legacy_widget_count:
        return

    if LEGACY_DASHBOARD_STATE_FILE.exists():
        default_paths["dashboard_state_file"].parent.mkdir(parents=True, exist_ok=True)
        default_paths["dashboard_state_file"].write_bytes(LEGACY_DASHBOARD_STATE_FILE.read_bytes())
    if LEGACY_DASHBOARD_MANIFEST_FILE.exists():
        default_paths["dashboard_manifest_file"].parent.mkdir(parents=True, exist_ok=True)
        default_paths["dashboard_manifest_file"].write_bytes(LEGACY_DASHBOARD_MANIFEST_FILE.read_bytes())
    if LEGACY_DASHBOARD_BOARDS_DIR.exists():
        for child in LEGACY_DASHBOARD_BOARDS_DIR.glob("*.json"):
            destination = default_paths["dashboard_boards_dir"] / child.name
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(child.read_bytes())


def ensure_project_files(project_id: str) -> None:
    paths = project_paths(project_id)
    paths["project_dir"].mkdir(parents=True, exist_ok=True)
    paths["dashboard_boards_dir"].mkdir(parents=True, exist_ok=True)
    if not paths["db_config_file"].exists():
        _write_json(paths["db_config_file"], DEFAULT_DB_CONFIG)


def initialize_project_store() -> dict[str, Any]:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    PROJECTS_DIR.mkdir(parents=True, exist_ok=True)

    manifest = _normalize_manifest(_read_json(PROJECTS_MANIFEST_FILE, default_projects_manifest()))
    _write_json(PROJECTS_MANIFEST_FILE, manifest)

    default_paths = project_paths(DEFAULT_PROJECT_ID)
    ensure_project_files(DEFAULT_PROJECT_ID)
    _copy_if_missing(LEGACY_DASHBOARD_STATE_FILE, default_paths["dashboard_state_file"])
    _copy_if_missing(LEGACY_DASHBOARD_MANIFEST_FILE, default_paths["dashboard_manifest_file"])
    _copy_if_missing(LEGACY_DASHBOARD_BOARDS_DIR, default_paths["dashboard_boards_dir"])
    _copy_if_missing(LEGACY_EVENT_CATALOG_FILE, default_paths["event_catalog_file"])
    _restore_default_project_from_legacy_if_needed()
    _cleanup_duplicate_default_projects()

    manifest = _normalize_manifest(_read_json(PROJECTS_MANIFEST_FILE, default_projects_manifest()))

    for project in manifest["projects"]:
        ensure_project_files(project["id"])

    return manifest


def load_projects_manifest() -> dict[str, Any]:
    initialize_project_store()
    return _normalize_manifest(_read_json(PROJECTS_MANIFEST_FILE, default_projects_manifest()))


def save_projects_manifest(manifest: dict[str, Any]) -> dict[str, Any]:
    normalized = _normalize_manifest(manifest)
    _write_json(PROJECTS_MANIFEST_FILE, normalized)
    return normalized


def get_active_project_id() -> str:
    manifest = load_projects_manifest()
    return manifest["activeProjectId"]


def get_project_db_config(project_id: str | None = None) -> dict[str, Any]:
    current_project_id = project_id or get_active_project_id()
    ensure_project_files(current_project_id)
    config = _read_json(project_db_config_file(current_project_id), DEFAULT_DB_CONFIG.copy())
    normalized = DEFAULT_DB_CONFIG.copy()
    if isinstance(config, dict):
        normalized.update(
            {
                "host": str(config.get("host") or DEFAULT_DB_CONFIG["host"]),
                "port": int(config.get("port") or DEFAULT_DB_CONFIG["port"]),
                "database": str(config.get("database") or DEFAULT_DB_CONFIG["database"]),
                "username": str(config.get("username") or DEFAULT_DB_CONFIG["username"]),
                "password": str(config.get("password") or DEFAULT_DB_CONFIG["password"]),
            }
        )
    _write_json(project_db_config_file(current_project_id), normalized)
    return normalized


def set_project_db_config(project_id: str, db_config: dict[str, Any] | None) -> dict[str, Any]:
    normalized = get_project_db_config(project_id)
    if isinstance(db_config, dict):
        normalized.update(
            {
                "host": str(db_config.get("host") or normalized["host"]),
                "port": int(db_config.get("port") or normalized["port"]),
                "database": str(db_config.get("database") or normalized["database"]),
                "username": str(db_config.get("username") or normalized["username"]),
                "password": str(db_config.get("password") or normalized["password"]),
            }
        )
    _write_json(project_db_config_file(project_id), normalized)
    return normalized


def list_projects() -> list[dict[str, Any]]:
    manifest = load_projects_manifest()
    projects: list[dict[str, Any]] = []
    for item in manifest["projects"]:
        projects.append(
            {
                **item,
                "db_config": get_project_db_config(item["id"]),
            }
        )
    return projects


def get_active_project() -> dict[str, Any]:
    active_project_id = get_active_project_id()
    for item in list_projects():
        if item["id"] == active_project_id:
            return item
    return list_projects()[0]


def activate_project(project_id: str) -> dict[str, Any]:
    normalized_project_id = _project_slug(project_id)
    manifest = load_projects_manifest()
    if not any(item["id"] == normalized_project_id for item in manifest["projects"]):
        raise ValueError("Project not found")
    manifest["activeProjectId"] = normalized_project_id
    save_projects_manifest(manifest)
    ensure_project_files(normalized_project_id)
    return get_active_project()


def create_project(name: str, db_config: dict[str, Any] | None = None, activate: bool = True) -> dict[str, Any]:
    project_name = str(name or "").strip()
    if not project_name:
        raise ValueError("Project name is required")

    manifest = load_projects_manifest()
    existing_ids = {item["id"] for item in manifest["projects"]}
    project_id = _unique_project_id(_project_slug(project_name), existing_ids)
    project_entry = {
        "id": project_id,
        "name": project_name,
        "created_at": datetime.now().isoformat(timespec="seconds"),
    }
    manifest["projects"].append(project_entry)
    if activate:
        manifest["activeProjectId"] = project_id
    save_projects_manifest(manifest)
    ensure_project_files(project_id)
    set_project_db_config(project_id, db_config)
    return {
        **project_entry,
        "db_config": get_project_db_config(project_id),
    }


def update_project(project_id: str, name: str | None = None, db_config: dict[str, Any] | None = None) -> dict[str, Any]:
    normalized_project_id = _project_slug(project_id)
    manifest = load_projects_manifest()
    matched_project: dict[str, Any] | None = None
    for item in manifest["projects"]:
        if item["id"] == normalized_project_id:
            matched_project = item
            if name:
                item["name"] = str(name).strip() or item["name"]
            break
    if matched_project is None:
        raise ValueError("Project not found")
    save_projects_manifest(manifest)
    ensure_project_files(normalized_project_id)
    set_project_db_config(normalized_project_id, db_config)
    return {
        **matched_project,
        "db_config": get_project_db_config(normalized_project_id),
    }


def delete_project(project_id: str) -> dict[str, Any]:
    normalized_project_id = _project_slug(project_id)
    if normalized_project_id == DEFAULT_PROJECT_ID:
        raise ValueError("Default project cannot be removed")

    manifest = load_projects_manifest()
    remaining_projects = [item for item in manifest["projects"] if item["id"] != normalized_project_id]
    if len(remaining_projects) == len(manifest["projects"]):
        raise ValueError("Project not found")

    manifest["projects"] = remaining_projects
    if manifest["activeProjectId"] == normalized_project_id:
        manifest["activeProjectId"] = remaining_projects[0]["id"] if remaining_projects else DEFAULT_PROJECT_ID
    save_projects_manifest(manifest)

    target_project_dir = project_dir(normalized_project_id)
    if target_project_dir.exists():
        shutil.rmtree(target_project_dir, ignore_errors=True)

    return {
        "deleted_project_id": normalized_project_id,
        "active_project_id": manifest["activeProjectId"],
    }


def get_project_settings_payload() -> dict[str, Any]:
    manifest = load_projects_manifest()
    projects = list_projects()
    active_project_id = manifest["activeProjectId"]
    active_project = next((item for item in projects if item["id"] == active_project_id), projects[0])
    return {
        "modules": [
            {"key": "project_management", "label": "项目管理"},
            {"key": "user_management", "label": "用户管理"},
        ],
        "active_project_id": active_project_id,
        "active_project": active_project,
        "projects": projects,
    }
