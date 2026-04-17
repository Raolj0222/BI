import json
import re
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from typing import Any

import pandas as pd
from sqlalchemy import create_engine
from sqlalchemy import text
from sqlalchemy.engine import URL


CURRENT_DIR = Path(__file__).resolve().parent
PROJECT_STORE_MODULE_PATH = CURRENT_DIR.parent / "project_store.py"
PROJECT_STORE_SPEC = spec_from_file_location("project_store_module", PROJECT_STORE_MODULE_PATH)
PROJECT_STORE_MODULE = module_from_spec(PROJECT_STORE_SPEC)
assert PROJECT_STORE_SPEC and PROJECT_STORE_SPEC.loader
PROJECT_STORE_SPEC.loader.exec_module(PROJECT_STORE_MODULE)
get_project_db_config = PROJECT_STORE_MODULE.get_project_db_config


class EventsProcessor:
    _engine = None
    _engine_signature = None
    USER_KEY = "user_id"

    def __init__(
        self,
        event: str | None = None,
        start_time: str | None = None,
        end_time: str | None = None,
    ):
        self.event = event.strip() if event else None
        self.start_time = start_time.strip() if start_time else None
        self.end_time = end_time.strip() if end_time else None
        db_config = get_project_db_config()
        engine_signature = (
            db_config["host"],
            int(db_config["port"]),
            db_config["database"],
            db_config["username"],
            db_config["password"],
        )
        if EventsProcessor._engine is None or EventsProcessor._engine_signature != engine_signature:
            EventsProcessor._engine = create_engine(
                URL.create(
                    "mysql+pymysql",
                    username=db_config["username"],
                    password=db_config["password"],
                    host=db_config["host"],
                    port=int(db_config["port"]),
                    database=db_config["database"],
                ),
                pool_pre_ping=True,
            )
            EventsProcessor._engine_signature = engine_signature
        self.engine = EventsProcessor._engine

    def parse_props(self, value: Any) -> dict[str, Any]:
        if value is None or (isinstance(value, float) and pd.isna(value)):
            return {}
        if isinstance(value, dict):
            return value
        if isinstance(value, str):
            value = value.strip()
            if not value:
                return {}
            try:
                parsed = json.loads(value)
                return parsed if isinstance(parsed, dict) else {}
            except json.JSONDecodeError:
                return {}
        return {}

    def normalize_event_name(self, event_name: Any) -> str:
        event_text = str(event_name).strip()
        normalized = re.sub(r"[^0-9a-zA-Z_]+", "_", event_text)
        normalized = re.sub(r"_+", "_", normalized).strip("_")
        return normalized or "unknown_event"

    def infer_value_type(self, value: Any) -> str | None:
        if value is None:
            return None
        if isinstance(value, (list, tuple, set)):
            return "array"
        if isinstance(value, dict):
            return "dict"
        if isinstance(value, bool):
            return "bool"
        if isinstance(value, int):
            return "int"
        if isinstance(value, float):
            return "float"
        if isinstance(value, str):
            return "str"
        if pd.api.types.is_scalar(value) and pd.isna(value):
            return None
        return type(value).__name__

    def rename_conflicting_props(self, df: pd.DataFrame) -> pd.Series:
        field_types_by_event: dict[str, dict[str, set[str]]] = {}

        for _, row in df.iterrows():
            event_name = self.normalize_event_name(row["event"])
            props = row["props_dict"]
            for key, value in props.items():
                value_type = self.infer_value_type(value)
                if value_type is None:
                    continue
                field_types_by_event.setdefault(key, {}).setdefault(event_name, set()).add(value_type)

        conflicting_fields = {
            key
            for key, event_types in field_types_by_event.items()
            if len({value_type for types in event_types.values() for value_type in types}) > 1
        }

        renamed_props = []
        for _, row in df.iterrows():
            event_name = self.normalize_event_name(row["event"])
            props = row["props_dict"]
            renamed_row = {}
            for key, value in props.items():
                target_key = f"{event_name}_{key}" if key in conflicting_fields else key
                renamed_row[target_key] = value
            renamed_props.append(renamed_row)

        return pd.Series(renamed_props)

    def build_query(self, source_table: str) -> str:
        user_key = self.USER_KEY
        conditions = [
            f"{user_key} IS NOT NULL",
            "event IS NOT NULL",
            f"TRIM(CAST({user_key} AS CHAR)) <> ''",
            "TRIM(event) <> ''",
        ]

        if self.event:
            escaped_event = self.event.replace("'", "''")
            conditions.append(f"event = '{escaped_event}'")

        if self.start_time:
            escaped_start_time = self.start_time.replace("'", "''")
            conditions.append(f"event_time >= '{escaped_start_time}'")

        if self.end_time:
            escaped_end_time = self.end_time.replace("'", "''")
            conditions.append(f"event_time <= '{escaped_end_time}'")

        where_clause = "\n          AND ".join(conditions)
        return f"""
        SELECT {user_key}, event_time, event, props
        FROM {source_table}
        WHERE {where_clause}
    """

    def get_events_with_props_columns(self, source_table: str = "events") -> pd.DataFrame:
        user_key = self.USER_KEY
        sql = self.build_query(source_table)
        df = pd.read_sql(sql, self.engine)
        df[user_key] = df[user_key].astype("string").str.strip()

        df["props_dict"] = df["props"].apply(self.parse_props)
        df["props_dict"] = self.rename_conflicting_props(df)
        props_df = pd.json_normalize(df["props_dict"])

        result_df = pd.concat(
            [
                df[[user_key, "event_time", "event"]].reset_index(drop=True),
                props_df.reset_index(drop=True),
            ],
            axis=1,
        )
        return result_df

    def get_event_names(self, source_table: str = "events") -> list[str]:
        conditions = [
            "event IS NOT NULL",
            "TRIM(event) <> ''",
        ]

        if self.start_time:
            escaped_start_time = self.start_time.replace("'", "''")
            conditions.append(f"event_time >= '{escaped_start_time}'")

        if self.end_time:
            escaped_end_time = self.end_time.replace("'", "''")
            conditions.append(f"event_time <= '{escaped_end_time}'")

        where_clause = "\n          AND ".join(conditions)
        sql = f"""
        SELECT DISTINCT event
        FROM {source_table}
        WHERE {where_clause}
        ORDER BY event
    """
        df = pd.read_sql(sql, self.engine)
        return df["event"].dropna().astype(str).str.strip().tolist()


def validate_db_connection(db_config: dict[str, Any] | None = None) -> dict[str, Any]:
    payload = db_config if isinstance(db_config, dict) else {}
    host = str(payload.get("host") or "").strip()
    database = str(payload.get("database") or "").strip()
    username = str(payload.get("username") or "").strip()
    password = str(payload.get("password") or "")

    try:
        port = int(payload.get("port") or 0)
    except (TypeError, ValueError):
        port = 0

    if not host:
        raise ValueError("Host 不能为空")
    if port <= 0:
        raise ValueError("Port 必须是有效端口")
    if not database:
        raise ValueError("Database 不能为空")
    if not username:
        raise ValueError("Username 不能为空")

    engine = create_engine(
        URL.create(
            "mysql+pymysql",
            username=username,
            password=password,
            host=host,
            port=port,
            database=database,
        ),
        pool_pre_ping=True,
        pool_recycle=1800,
        connect_args={"connect_timeout": 5},
    )
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    finally:
        engine.dispose()

    return {
        "ok": True,
        "message": "数据库连接成功",
    }


if __name__ == "__main__":
    processor = EventsProcessor(event=None, start_time=None, end_time=None)
    result = processor.get_events_with_props_columns()
    print(result.head())
