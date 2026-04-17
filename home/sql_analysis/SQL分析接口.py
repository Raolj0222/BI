import re
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from typing import Any

import pandas as pd


CURRENT_DIR = Path(__file__).resolve().parent
HOME_DIR = CURRENT_DIR.parent
COMMON_MODULE_PATH = HOME_DIR / "analysis_common.py"
COMMON_SPEC = spec_from_file_location("analysis_common_module", COMMON_MODULE_PATH)
COMMON_MODULE = module_from_spec(COMMON_SPEC)
assert COMMON_SPEC and COMMON_SPEC.loader
COMMON_SPEC.loader.exec_module(COMMON_MODULE)
EventsAnalysisBase = COMMON_MODULE.EventsAnalysisBase


class SQLAnalysisAPI(EventsAnalysisBase):
    TABLE_NAME = "events"
    MAX_RESULT_ROWS = 1000
    ALLOWED_SQL_PREFIX = re.compile(r"^\s*(select|with)\b", re.IGNORECASE)
    DISALLOWED_SQL_KEYWORDS = re.compile(
        r"\b(insert|update|delete|drop|alter|create|truncate|replace|grant|revoke|merge|call|attach|detach|pragma|vacuum)\b",
        re.IGNORECASE,
    )

    def build_table_schema(self, force_refresh: bool = False) -> pd.DataFrame:
        if force_refresh:
            self.clear_caches()

        sample_df = pd.read_sql(
            """
            SELECT *
            FROM (
                SELECT
                    *,
                    ROW_NUMBER() OVER (PARTITION BY event ORDER BY event_time DESC) AS rn
                FROM events
                WHERE event IS NOT NULL
                  AND TRIM(event) <> ''
            ) AS ranked_events
            WHERE rn = 1
            ORDER BY event
            """,
            self.get_processor().engine,
        )

        if "rn" in sample_df.columns:
            sample_df = sample_df.drop(columns=["rn"])

        for column in sample_df.columns:
            series = sample_df[column]
            converted = pd.to_datetime(series, errors="coerce")
            if converted.notna().any() and ("time" in str(column).lower() or pd.api.types.is_datetime64_any_dtype(series)):
                sample_df[column] = converted.dt.strftime("%Y-%m-%d %H:%M:%S").fillna("")
            else:
                sample_df[column] = series.where(series.notna(), "").astype(str)

        return sample_df.reset_index(drop=True)

    def validate_sql(self, sql: str) -> str:
        normalized_sql = str(sql or "").strip()
        if not normalized_sql:
            raise ValueError("SQL 不能为空")
        if not self.ALLOWED_SQL_PREFIX.search(normalized_sql):
            raise ValueError("仅支持只读 SELECT / WITH 查询")
        sql_without_trailing = normalized_sql[:-1] if normalized_sql.endswith(";") else normalized_sql
        if ";" in sql_without_trailing:
            raise ValueError("仅支持单条 SQL 查询")
        if self.DISALLOWED_SQL_KEYWORDS.search(normalized_sql):
            raise ValueError("SQL 中包含不允许的写操作或管理语句")
        return normalized_sql.rstrip(";")

    def run_sql(self, sql: str, force_refresh: bool = False) -> pd.DataFrame:
        validated_sql = self.validate_sql(sql)
        if force_refresh:
            self.clear_caches()

        result_df = pd.read_sql(validated_sql, self.get_processor().engine)
        if len(result_df) > self.MAX_RESULT_ROWS:
            result_df = result_df.head(self.MAX_RESULT_ROWS).copy()

        for column in result_df.columns:
            series = result_df[column]
            if pd.api.types.is_datetime64_any_dtype(series):
                result_df[column] = pd.to_datetime(series, errors="coerce").dt.strftime("%Y-%m-%d %H:%M:%S").fillna("")

        return result_df

    def handle(self, interface_name: str, **kwargs: Any) -> pd.DataFrame:
        if interface_name == "表结构":
            return self.build_table_schema(force_refresh=bool(kwargs.get("force_refresh")))
        if interface_name == "执行SQL":
            return self.run_sql(
                sql=kwargs.get("sql", ""),
                force_refresh=bool(kwargs.get("force_refresh")),
            )
        raise ValueError(f"Unsupported interface name: {interface_name}")
