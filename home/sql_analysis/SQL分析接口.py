import re
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from typing import Any, Optional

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
    SAMPLE_TABLES = {"events", "users"}
    MAX_RESULT_ROWS = 1000
    ALLOWED_SQL_PREFIX = re.compile(r"^\s*(select|with)\b", re.IGNORECASE)
    DISALLOWED_SQL_KEYWORDS = re.compile(
        r"\b(insert|update|delete|drop|alter|create|truncate|replace|grant|revoke|merge|call|attach|detach|pragma|vacuum)\b",
        re.IGNORECASE,
    )
    SQL_TABLE_TOKEN = re.compile(r"\b(from|join)\s+`?(events|users)`?\b", re.IGNORECASE)

    def normalize_sample_table(self, table_name: Optional[str]) -> str:
        normalized_table = str(table_name or self.TABLE_NAME).strip().lower()
        if normalized_table not in self.SAMPLE_TABLES:
            raise ValueError("仅支持查看 events / users 表样例")
        return normalized_table

    def build_table_schema(self, table_name: Optional[str] = None, force_refresh: bool = False) -> pd.DataFrame:
        if force_refresh:
            self.clear_caches()

        normalized_table = self.normalize_sample_table(table_name)
        if normalized_table == "events":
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
        else:
            sample_df = pd.read_sql(
                """
                SELECT *
                FROM users
                ORDER BY user_id
                LIMIT 50
                """,
                self.get_processor().engine,
            )

        if "rn" in sample_df.columns:
            sample_df = sample_df.drop(columns=["rn"])

        for column in sample_df.columns:
            series = sample_df[column]
            column_name = str(column).lower()
            is_temporal_column = (
                "time" in column_name
                or "date" in column_name
                or column_name == "dt"
                or pd.api.types.is_datetime64_any_dtype(series)
            )
            if is_temporal_column:
                converted = pd.to_datetime(series, errors="coerce")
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

    def quote_identifier(self, value: str) -> str:
        return f"`{str(value).replace('`', '``')}`"

    def quote_literal(self, value: str) -> str:
        return "'" + str(value).replace("\\", "\\\\").replace("'", "''") + "'"

    def build_user_filter_sql(self, user_filter_group: Any) -> str:
        normalized_group = self.normalize_filter_group(user_filter_group)
        conditions = normalized_group["conditions"]
        if not conditions:
            return ""

        processor = self.get_processor()
        columns_df = pd.read_sql("SHOW COLUMNS FROM users", processor.engine)
        allowed_columns = {str(column).strip() for column in columns_df.get("Field", []) if str(column).strip()}
        condition_sql: list[str] = []
        for condition in conditions:
            field = str(condition.get("field") or "").strip()
            if field not in allowed_columns or field == "props":
                condition_sql.append("1 = 0")
                continue
            column_sql = self.quote_identifier(field)
            operator = str(condition.get("operator") or "=").strip().lower()
            value_sql = self.quote_literal(str(condition.get("value") or ""))
            text_expr = f"CAST({column_sql} AS CHAR)"
            if operator == "is_empty":
                condition_sql.append(f"({column_sql} IS NULL OR TRIM({text_expr}) = '')")
            elif operator == "is_not_empty":
                condition_sql.append(f"({column_sql} IS NOT NULL AND TRIM({text_expr}) <> '')")
            elif operator == "=":
                condition_sql.append(f"{text_expr} = {value_sql}")
            elif operator == "!=":
                condition_sql.append(f"({text_expr} <> {value_sql} OR {column_sql} IS NULL)")
            elif operator == "contains":
                condition_sql.append(f"{text_expr} LIKE CONCAT('%', {value_sql}, '%')")
            elif operator == "not_contains":
                condition_sql.append(f"({text_expr} NOT LIKE CONCAT('%', {value_sql}, '%') OR {column_sql} IS NULL)")
            elif operator in {">", ">=", "<", "<="}:
                condition_sql.append(f"CAST({column_sql} AS DECIMAL(30, 8)) {operator} CAST({value_sql} AS DECIMAL(30, 8))")

        if not condition_sql:
            return ""
        sql_parts = [f"({condition_sql[0]})"]
        for index, item in enumerate(condition_sql[1:], start=1):
            connector = str(conditions[index].get("connector") or normalized_group["logic"]).strip().lower()
            joiner = " OR " if connector == "or" else " AND "
            sql_parts.append(f"{joiner}({item})")
        return "".join(sql_parts)

    def apply_user_filter_to_sql(self, sql: str, user_filter_group: Any) -> str:
        user_where_sql = self.build_user_filter_sql(user_filter_group)
        if not user_where_sql:
            return sql

        def replace_table(match: re.Match[str]) -> str:
            keyword = match.group(1)
            table_name = match.group(2).lower()
            replacement = "filtered_events" if table_name == "events" else "filtered_users"
            return f"{keyword} {replacement}"

        rewritten_sql = self.SQL_TABLE_TOKEN.sub(replace_table, sql)
        ctes = (
            "filtered_users AS ("
            f"SELECT * FROM users WHERE {user_where_sql}"
            "), "
            "filtered_events AS ("
            "SELECT e.* FROM events e "
            "INNER JOIN filtered_users fu ON CAST(e.user_id AS CHAR) = CAST(fu.user_id AS CHAR)"
            ")"
        )
        if re.match(r"^\s*with\b", rewritten_sql, re.IGNORECASE):
            return re.sub(r"^\s*with\b", f"WITH {ctes},", rewritten_sql, count=1, flags=re.IGNORECASE)
        return f"WITH {ctes} {rewritten_sql}"

    def run_sql(self, sql: str, force_refresh: bool = False, user_filter_group: Any = None) -> pd.DataFrame:
        validated_sql = self.validate_sql(sql)
        if force_refresh:
            self.clear_caches()

        validated_sql = self.apply_user_filter_to_sql(validated_sql, user_filter_group)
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
            return self.build_table_schema(
                table_name=kwargs.get("table_name") or kwargs.get("table"),
                force_refresh=bool(kwargs.get("force_refresh")),
            )
        if interface_name == "执行SQL":
            return self.run_sql(
                sql=kwargs.get("sql", ""),
                force_refresh=bool(kwargs.get("force_refresh")),
                user_filter_group=kwargs.get("user_filter_group"),
            )
        raise ValueError(f"Unsupported interface name: {interface_name}")
