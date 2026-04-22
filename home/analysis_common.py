import json
from datetime import datetime, timedelta
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from typing import Any

import pandas as pd


CURRENT_DIR = Path(__file__).resolve().parent
DATA_DIR = CURRENT_DIR.parent / "data"
DB_MODULE_PATH = CURRENT_DIR / "数据库连接.py"
DB_SPEC = spec_from_file_location("events_db_module", DB_MODULE_PATH)
DB_MODULE = module_from_spec(DB_SPEC)
assert DB_SPEC and DB_SPEC.loader
DB_SPEC.loader.exec_module(DB_MODULE)
EventsProcessor = DB_MODULE.EventsProcessor
PROJECT_STORE_MODULE_PATH = CURRENT_DIR.parent / "project_store.py"
PROJECT_STORE_SPEC = spec_from_file_location("project_store_module", PROJECT_STORE_MODULE_PATH)
PROJECT_STORE_MODULE = module_from_spec(PROJECT_STORE_SPEC)
assert PROJECT_STORE_SPEC and PROJECT_STORE_SPEC.loader
PROJECT_STORE_SPEC.loader.exec_module(PROJECT_STORE_MODULE)
project_paths = PROJECT_STORE_MODULE.project_paths


class EventsAnalysisBase:
    USER_KEY = "user_id"
    DEFAULT_CATALOG_REFRESH_MINUTES = 60

    def __init__(self):
        self.supported_aggregations = {
            "sum": "sum",
            "avg": "mean",
            "mean": "mean",
            "max": "max",
            "min": "min",
            "count": "count",
            "nunique": "nunique",
        }
        self._events_cache: dict[
            tuple[str | None, str | None, str | None, str | None, str | None, str | None],
            pd.DataFrame,
        ] = {}
        self._event_base_cache: dict[str, pd.DataFrame] = {}
        self._schema_cache: dict[
            tuple[str | None, str | None, str | None, str | None, str | None, str | None],
            pd.DataFrame,
        ] = {}
        self._users_cache: pd.DataFrame | None = None
        self._catalog_cache: dict[str, Any] | None = None

    def get_processor(
        self,
        event: str | None = None,
        start_time: str | None = None,
        end_time: str | None = None,
    ) -> Any:
        return EventsProcessor(
            event=event,
            start_time=start_time,
            end_time=end_time,
        )

    def get_cache_key(
        self,
        event: str | None = None,
        start_time: str | None = None,
        end_time: str | None = None,
        filter_column: str | None = None,
        filter_operator: str | None = None,
        filter_value: str | None = None,
    ) -> tuple[str | None, str | None, str | None, str | None, str | None, str | None]:
        return (event, start_time, end_time, filter_column, filter_operator, filter_value)

    def clear_caches(self) -> None:
        self._events_cache.clear()
        self._event_base_cache.clear()
        self._schema_cache.clear()
        self._users_cache = None
        self._catalog_cache = None

    def _default_event_catalog(self) -> dict[str, Any]:
        return {
            "updated_at": "",
            "refresh_interval_minutes": self.DEFAULT_CATALOG_REFRESH_MINUTES,
            "events": [],
            "schema": [],
        }

    def _read_event_catalog_file(self) -> dict[str, Any]:
        event_catalog_file = project_paths()["event_catalog_file"]
        if not event_catalog_file.exists():
            return self._default_event_catalog()
        try:
            payload = json.loads(event_catalog_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return self._default_event_catalog()
        if not isinstance(payload, dict):
            return self._default_event_catalog()

        catalog = self._default_event_catalog()
        catalog.update(payload)
        normalized_events: list[dict[str, str]] = []
        if isinstance(catalog.get("events"), list):
            for item in catalog["events"]:
                if isinstance(item, dict):
                    event_name = str(item.get("event") or "").strip()
                    if not event_name:
                        continue
                    normalized_events.append(
                        {
                            "event": event_name,
                            "display_name": str(item.get("display_name") or event_name),
                        }
                    )
                else:
                    event_name = str(item).strip()
                    if not event_name:
                        continue
                    normalized_events.append({"event": event_name, "display_name": event_name})
        catalog["events"] = normalized_events

        normalized_schema: list[dict[str, Any]] = []
        if isinstance(catalog.get("schema"), list):
            for item in catalog["schema"]:
                if not isinstance(item, dict):
                    continue
                event_name = str(item.get("event") or "").strip()
                col_name = str(item.get("col_name") or "").strip()
                if not event_name or not col_name:
                    continue
                normalized_schema.append(
                    {
                        "event": event_name,
                        "col_name": col_name,
                        "type": str(item.get("type") or "unknown"),
                        "reason": item.get("reason") if isinstance(item.get("reason"), list) else self.get_reasons_by_type(str(item.get("type") or "unknown")),
                        "display_name": str(item.get("display_name") or col_name),
                        "event_display_name": str(item.get("event_display_name") or event_name),
                    }
                )
        catalog["schema"] = normalized_schema
        return catalog

    def _write_event_catalog_file(self, catalog: dict[str, Any]) -> dict[str, Any]:
        event_catalog_file = project_paths()["event_catalog_file"]
        event_catalog_file.parent.mkdir(parents=True, exist_ok=True)
        event_catalog_file.write_text(
            json.dumps(catalog, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        self._catalog_cache = catalog
        return catalog

    def _should_refresh_event_catalog(self, catalog: dict[str, Any], force_refresh: bool = False) -> bool:
        if force_refresh:
            return True
        updated_at = str(catalog.get("updated_at") or "").strip()
        if not updated_at:
            return True
        try:
            updated_dt = datetime.fromisoformat(updated_at)
        except ValueError:
            return True
        refresh_interval = max(1, int(catalog.get("refresh_interval_minutes") or self.DEFAULT_CATALOG_REFRESH_MINUTES))
        return datetime.now() - updated_dt >= timedelta(minutes=refresh_interval)

    def _build_event_catalog(self, refresh_interval_minutes: int | None = None) -> dict[str, Any]:
        previous_catalog = self._catalog_cache or self._read_event_catalog_file()
        event_display_name_map = {
            str(item.get("event") or "").strip(): str(item.get("display_name") or item.get("event") or "").strip()
            for item in previous_catalog.get("events", [])
            if isinstance(item, dict) and str(item.get("event") or "").strip()
        }
        field_display_name_map = {
            (
                str(item.get("event") or "").strip(),
                str(item.get("col_name") or "").strip(),
            ): str(item.get("display_name") or item.get("col_name") or "").strip()
            for item in previous_catalog.get("schema", [])
            if isinstance(item, dict)
            and str(item.get("event") or "").strip()
            and str(item.get("col_name") or "").strip()
        }

        self.clear_caches()
        events_df = self.get_processor(
            event=None,
            start_time=None,
            end_time=None,
        ).get_events_with_props_columns()
        events_df = self.prepare_events_dataframe(events_df)

        if events_df.empty:
            return {
                "updated_at": datetime.now().isoformat(timespec="seconds"),
                "refresh_interval_minutes": int(refresh_interval_minutes or self.DEFAULT_CATALOG_REFRESH_MINUTES),
                "events": [],
                "schema": [],
            }

        event_names = (
            events_df["event"]
            .dropna()
            .astype("string")
            .str.strip()
        )
        event_names = sorted([name for name in event_names.unique().tolist() if name])

        records: list[dict[str, Any]] = []
        for event_name, group in events_df.groupby("event", dropna=False):
            for column in group.columns:
                if column == "event":
                    continue
                non_null_series = group[column].dropna()
                if non_null_series.empty:
                    continue
                field_type = self.infer_series_type(non_null_series)
                records.append(
                    {
                        "event": event_name,
                        "col_name": column,
                        "type": field_type,
                        "reason": self.get_reasons_by_type(field_type),
                        "display_name": field_display_name_map.get((str(event_name), str(column)), str(column)),
                        "event_display_name": event_display_name_map.get(str(event_name), str(event_name)),
                    }
                )

        # Preserve custom user-table field display names stored in catalog.
        users_records: list[dict[str, Any]] = []
        for item in previous_catalog.get("schema", []):
            if not isinstance(item, dict):
                continue
            event_name = str(item.get("event") or "").strip()
            col_name = str(item.get("col_name") or "").strip()
            if event_name != "users" or not col_name:
                continue
            users_records.append(
                {
                    "event": event_name,
                    "col_name": col_name,
                    "type": str(item.get("type") or "unknown"),
                    "reason": item.get("reason") if isinstance(item.get("reason"), list) else self.get_reasons_by_type(str(item.get("type") or "unknown")),
                    "display_name": str(item.get("display_name") or col_name),
                    "event_display_name": str(item.get("event_display_name") or event_name),
                }
            )
        if users_records:
            existing_keys = {(str(item.get("event")), str(item.get("col_name"))) for item in records}
            for item in users_records:
                item_key = (str(item.get("event")), str(item.get("col_name")))
                if item_key not in existing_keys:
                    records.append(item)

        return {
            "updated_at": datetime.now().isoformat(timespec="seconds"),
            "refresh_interval_minutes": int(refresh_interval_minutes or self.DEFAULT_CATALOG_REFRESH_MINUTES),
            "events": [
                {
                    "event": event_name,
                    "display_name": event_display_name_map.get(str(event_name), str(event_name)),
                }
                for event_name in event_names
            ],
            "schema": records,
        }

    def get_event_catalog(self, force_refresh: bool = False) -> dict[str, Any]:
        catalog = self._catalog_cache or self._read_event_catalog_file()
        refresh_interval = int(catalog.get("refresh_interval_minutes") or self.DEFAULT_CATALOG_REFRESH_MINUTES)
        if self._should_refresh_event_catalog(catalog, force_refresh=force_refresh):
            catalog = self._build_event_catalog(refresh_interval_minutes=refresh_interval)
            self._write_event_catalog_file(catalog)
        self._catalog_cache = catalog
        return catalog

    def update_event_catalog_settings(self, refresh_interval_minutes: int) -> dict[str, Any]:
        catalog = self._catalog_cache or self._read_event_catalog_file()
        catalog["refresh_interval_minutes"] = max(1, int(refresh_interval_minutes))
        return self._write_event_catalog_file(catalog)

    def update_event_display_name(self, event_name: str, display_name: str) -> dict[str, Any]:
        catalog = self._catalog_cache or self._read_event_catalog_file()
        raw_event_name = str(event_name or "").strip()
        next_display_name = str(display_name or raw_event_name).strip() or raw_event_name
        matched = False
        for item in catalog["events"]:
            if item.get("event") == raw_event_name:
                item["display_name"] = next_display_name
                matched = True
        if not matched and raw_event_name:
            catalog["events"].append({"event": raw_event_name, "display_name": next_display_name})
        for item in catalog["schema"]:
            if item.get("event") == raw_event_name:
                item["event_display_name"] = next_display_name
        return self._write_event_catalog_file(catalog)

    def update_field_display_name(self, event_name: str, col_name: str, display_name: str) -> dict[str, Any]:
        catalog = self._catalog_cache or self._read_event_catalog_file()
        raw_event_name = str(event_name or "").strip()
        raw_col_name = str(col_name or "").strip()
        next_display_name = str(display_name or raw_col_name).strip() or raw_col_name
        matched = False
        for item in catalog["schema"]:
            if item.get("event") == raw_event_name and item.get("col_name") == raw_col_name:
                item["display_name"] = next_display_name
                matched = True
        if not matched and raw_event_name and raw_col_name:
            catalog["schema"].append(
                {
                    "event": raw_event_name,
                    "col_name": raw_col_name,
                    "type": "unknown",
                    "reason": self.get_reasons_by_type("unknown"),
                    "display_name": next_display_name,
                    "event_display_name": raw_event_name,
                }
            )
        return self._write_event_catalog_file(catalog)

    def prepare_events_dataframe(self, df: pd.DataFrame) -> pd.DataFrame:
        prepared_df = df.copy()
        if "event_time" in prepared_df.columns:
            prepared_df["event_time"] = pd.to_datetime(prepared_df["event_time"], errors="coerce")
        return prepared_df

    def filter_events_by_time(
        self,
        df: pd.DataFrame,
        start_time: str | None = None,
        end_time: str | None = None,
    ) -> pd.DataFrame:
        filtered_df = df.copy()
        if "event_time" not in filtered_df.columns:
            return filtered_df

        if start_time:
            start_ts = pd.to_datetime(start_time, errors="coerce")
            if pd.notna(start_ts):
                filtered_df = filtered_df[filtered_df["event_time"] >= start_ts]

        if end_time:
            end_ts = pd.to_datetime(end_time, errors="coerce")
            if pd.notna(end_ts):
                filtered_df = filtered_df[filtered_df["event_time"] <= end_ts]

        return filtered_df

    def filter_events_by_condition(
        self,
        df: pd.DataFrame,
        filter_column: str | None = None,
        filter_operator: str | None = None,
        filter_value: str | None = None,
    ) -> pd.DataFrame:
        if not filter_column or not filter_operator or filter_value is None or filter_value == "":
            return df
        if filter_column not in df.columns:
            return df.iloc[0:0].copy()

        filtered_df = df.copy()
        series = filtered_df[filter_column]
        operator = filter_operator.strip().lower()
        raw_value = str(filter_value).strip()

        numeric_series = pd.to_numeric(series, errors="coerce")
        numeric_value = pd.to_numeric(pd.Series([raw_value]), errors="coerce").iloc[0]

        if operator == "=":
            return filtered_df[series.astype("string") == raw_value]
        if operator == "!=":
            return filtered_df[series.astype("string") != raw_value]
        if operator in {">", ">=", "<", "<="}:
            if pd.isna(numeric_value):
                return filtered_df.iloc[0:0].copy()
            if operator == ">":
                return filtered_df[numeric_series > numeric_value]
            if operator == ">=":
                return filtered_df[numeric_series >= numeric_value]
            if operator == "<":
                return filtered_df[numeric_series < numeric_value]
            return filtered_df[numeric_series <= numeric_value]
        if operator == "contains":
            return filtered_df[series.astype("string").str.contains(raw_value, na=False)]
        return filtered_df

    def normalize_filter_group(self, payload: Any) -> dict[str, Any]:
        if isinstance(payload, str):
            payload_text = payload.strip()
            if not payload_text:
                return {"logic": "and", "conditions": []}
            try:
                payload = json.loads(payload_text)
            except json.JSONDecodeError:
                return {"logic": "and", "conditions": []}
        if not isinstance(payload, dict):
            return {"logic": "and", "conditions": []}

        logic = str(payload.get("logic") or "and").strip().lower()
        if logic not in {"and", "or"}:
            logic = "and"

        conditions: list[dict[str, str]] = []
        raw_conditions = payload.get("conditions")
        if isinstance(raw_conditions, list):
            for index, item in enumerate(raw_conditions):
                if not isinstance(item, dict):
                    continue
                field = str(item.get("field") or item.get("col_name") or "").strip()
                operator = str(item.get("operator") or "=").strip().lower()
                value = str(item.get("value") or "")
                source = str(item.get("source") or "").strip().lower()
                connector = str(item.get("connector") or item.get("logic") or logic).strip().lower()
                if not field:
                    continue
                if operator not in {"=", "!=", ">", ">=", "<", "<=", "contains", "not_contains", "is_empty", "is_not_empty"}:
                    operator = "="
                if connector not in {"and", "or"}:
                    connector = logic
                if operator not in {"is_empty", "is_not_empty"} and value == "":
                    continue
                conditions.append(
                    {
                        "source": source,
                        "field": field,
                        "operator": operator,
                        "value": value,
                        "connector": "and" if index == 0 else connector,
                    }
                )

        return {"logic": logic, "conditions": conditions}

    def build_condition_mask(self, df: pd.DataFrame, field: str, operator: str, value: str) -> pd.Series:
        if field not in df.columns:
            return pd.Series(False, index=df.index)

        series = df[field]
        operator = str(operator or "=").strip().lower()
        raw_value = str(value or "").strip()

        if operator == "is_empty":
            return series.isna() | (series.astype("string").str.strip() == "")
        if operator == "is_not_empty":
            return series.notna() & (series.astype("string").str.strip() != "")
        if operator == "=":
            return series.astype("string") == raw_value
        if operator == "!=":
            return series.astype("string") != raw_value
        if operator == "contains":
            return series.astype("string").str.contains(raw_value, na=False)
        if operator == "not_contains":
            return ~series.astype("string").str.contains(raw_value, na=False)
        if operator in {">", ">=", "<", "<="}:
            numeric_series = pd.to_numeric(series, errors="coerce")
            numeric_value = pd.to_numeric(pd.Series([raw_value]), errors="coerce").iloc[0]
            if pd.isna(numeric_value):
                return pd.Series(False, index=df.index)
            if operator == ">":
                return numeric_series > numeric_value
            if operator == ">=":
                return numeric_series >= numeric_value
            if operator == "<":
                return numeric_series < numeric_value
            return numeric_series <= numeric_value
        return pd.Series(True, index=df.index)

    def apply_filter_group(self, df: pd.DataFrame, filter_group: Any) -> pd.DataFrame:
        normalized_group = self.normalize_filter_group(filter_group)
        conditions = normalized_group["conditions"]
        if not conditions:
            return df

        first_condition = conditions[0]
        combined_mask = self.build_condition_mask(
            df,
            field=first_condition["field"],
            operator=first_condition["operator"],
            value=first_condition["value"],
        )
        for condition in conditions[1:]:
            next_mask = self.build_condition_mask(
                df,
                field=condition["field"],
                operator=condition["operator"],
                value=condition["value"],
            )
            if condition.get("connector") == "or":
                combined_mask = combined_mask | next_mask
            else:
                combined_mask = combined_mask & next_mask

        return df[combined_mask].copy()

    def build_legacy_filter_group(
        self,
        filter_column: str | None = None,
        filter_operator: str | None = None,
        filter_value: str | None = None,
    ) -> dict[str, Any]:
        if not filter_column or not filter_operator or filter_value is None or filter_value == "":
            return {"logic": "and", "conditions": []}
        return {
            "logic": "and",
            "conditions": [
                {
                    "source": "event",
                    "field": filter_column,
                    "operator": filter_operator,
                    "value": filter_value,
                }
            ],
        }

    def get_user_attributes_dataframe(self) -> pd.DataFrame:
        if self._users_cache is not None:
            return self._users_cache.copy()

        processor = self.get_processor()
        columns_df = pd.read_sql("SHOW COLUMNS FROM users", processor.engine)
        columns = [str(column).strip() for column in columns_df.get("Field", []) if str(column).strip()]
        selected_columns = [column for column in columns if column != "props"]
        if self.USER_KEY not in selected_columns:
            return pd.DataFrame(columns=[self.USER_KEY])

        quoted_columns = ", ".join(f"`{column}`" for column in selected_columns)
        users_df = pd.read_sql(f"SELECT {quoted_columns} FROM users", processor.engine)
        users_df[self.USER_KEY] = users_df[self.USER_KEY].astype("string").str.strip()
        users_df = users_df[
            users_df[self.USER_KEY].notna() &
            (users_df[self.USER_KEY] != "")
        ].drop_duplicates(subset=[self.USER_KEY], keep="last")
        self._users_cache = users_df.reset_index(drop=True)
        return self._users_cache.copy()

    def filter_events_by_user_attributes(self, events_df: pd.DataFrame, user_filter_group: Any) -> pd.DataFrame:
        normalized_group = self.normalize_filter_group(user_filter_group)
        if not normalized_group["conditions"]:
            return events_df
        if self.USER_KEY not in events_df.columns:
            return events_df.iloc[0:0].copy()

        users_df = self.get_user_attributes_dataframe()
        matched_users_df = self.apply_filter_group(users_df, normalized_group)
        if matched_users_df.empty:
            return events_df.iloc[0:0].copy()

        matched_user_ids = set(matched_users_df[self.USER_KEY].dropna().astype("string").str.strip())
        filtered_df = events_df.copy()
        event_user_ids = filtered_df[self.USER_KEY].astype("string").str.strip()
        return filtered_df[event_user_ids.isin(matched_user_ids)].copy()

    def get_processed_events(
        self,
        event: str | None = None,
        start_time: str | None = None,
        end_time: str | None = None,
        filter_column: str | None = None,
        filter_operator: str | None = None,
        filter_value: str | None = None,
        filter_group: Any = None,
        user_filter_group: Any = None,
    ) -> pd.DataFrame:
        if filter_group is not None or user_filter_group is not None:
            fetched_df = self.get_processor(
                event=event,
                start_time=start_time,
                end_time=end_time,
            ).get_events_with_props_columns()
            fetched_df = self.prepare_events_dataframe(fetched_df)
            fetched_df = self.apply_filter_group(fetched_df, filter_group)
            fetched_df = self.filter_events_by_user_attributes(fetched_df, user_filter_group)
            legacy_group = self.build_legacy_filter_group(filter_column, filter_operator, filter_value)
            fetched_df = self.apply_filter_group(fetched_df, legacy_group)
            return fetched_df.reset_index(drop=True)

        cache_key = self.get_cache_key(
            event=event,
            start_time=start_time,
            end_time=end_time,
            filter_column=filter_column,
            filter_operator=filter_operator,
            filter_value=filter_value,
        )
        if cache_key not in self._events_cache:
            if event:
                if event not in self._event_base_cache:
                    base_df = self.get_processor(
                        event=event,
                        start_time=None,
                        end_time=None,
                    ).get_events_with_props_columns()
                    self._event_base_cache[event] = self.prepare_events_dataframe(base_df)

                filtered_df = self.filter_events_by_time(
                    self._event_base_cache[event],
                    start_time=start_time,
                    end_time=end_time,
                )
                filtered_df = self.filter_events_by_condition(
                    filtered_df,
                    filter_column=filter_column,
                    filter_operator=filter_operator,
                    filter_value=filter_value,
                )
                self._events_cache[cache_key] = filtered_df.reset_index(drop=True)
            else:
                fetched_df = self.get_processor(
                    event=event,
                    start_time=start_time,
                    end_time=end_time,
                ).get_events_with_props_columns()
                fetched_df = self.prepare_events_dataframe(fetched_df)
                fetched_df = self.filter_events_by_condition(
                    fetched_df,
                    filter_column=filter_column,
                    filter_operator=filter_operator,
                    filter_value=filter_value,
                )
                self._events_cache[cache_key] = fetched_df
        return self._events_cache[cache_key].copy()

    def infer_series_type(self, series: pd.Series) -> str:
        if series.name in {"id", self.USER_KEY}:
            return "string"
        non_null_series = series.dropna()
        if non_null_series.empty:
            return "unknown"
        if pd.api.types.is_bool_dtype(non_null_series):
            return "bool"
        if pd.api.types.is_numeric_dtype(non_null_series):
            return "number"
        if pd.api.types.is_datetime64_any_dtype(non_null_series):
            return "datetime"
        return "string"

    def get_reasons_by_type(self, field_type: str) -> list[str]:
        reasons_map = {
            "number": ["sum", "avg", "max", "min", "count", "nunique"],
            "datetime": ["max", "min", "count", "nunique"],
            "bool": ["count", "nunique"],
            "string": ["count", "nunique"],
            "unknown": ["count"],
        }
        return reasons_map.get(field_type, ["count"])

    def get_event_schema(
        self,
        event: str | None = None,
        start_time: str | None = None,
        end_time: str | None = None,
        filter_column: str | None = None,
        filter_operator: str | None = None,
        filter_value: str | None = None,
        filter_group: Any = None,
        user_filter_group: Any = None,
        use_catalog: bool = False,
        force_refresh: bool = False,
    ) -> pd.DataFrame:
        if use_catalog:
            catalog = self.get_event_catalog(force_refresh=force_refresh)
            schema_df = pd.DataFrame(catalog.get("schema", []))
            if schema_df.empty:
                return pd.DataFrame(columns=["event", "col_name", "type", "reason", "display_name", "event_display_name"])
            if event:
                schema_df = schema_df[schema_df["event"] == event]
            return schema_df.reset_index(drop=True)

        use_dynamic_filters = filter_group is not None or user_filter_group is not None
        cache_key = self.get_cache_key(
            event=event,
            start_time=start_time,
            end_time=end_time,
            filter_column=filter_column,
            filter_operator=filter_operator,
            filter_value=filter_value,
        )
        if not use_dynamic_filters and cache_key in self._schema_cache:
            return self._schema_cache[cache_key].copy()

        events_df = self.get_processed_events(
            event=event,
            start_time=start_time,
            end_time=end_time,
            filter_column=filter_column,
            filter_operator=filter_operator,
            filter_value=filter_value,
            filter_group=filter_group,
            user_filter_group=user_filter_group,
        )

        if events_df.empty:
            return pd.DataFrame(columns=["event", "col_name", "type", "reason"])

        records: list[dict[str, Any]] = []
        for event_name, group in events_df.groupby("event", dropna=False):
            for column in group.columns:
                if column == "event":
                    continue
                non_null_series = group[column].dropna()
                if non_null_series.empty:
                    continue
                field_type = self.infer_series_type(non_null_series)
                records.append(
                    {
                        "event": event_name,
                        "col_name": column,
                        "type": field_type,
                        "reason": self.get_reasons_by_type(field_type),
                    }
                )

        result_df = pd.DataFrame(records)
        if not use_dynamic_filters:
            self._schema_cache[cache_key] = result_df
        return result_df.copy()

    def list_event_names(
        self,
        start_time: str | None = None,
        end_time: str | None = None,
        use_catalog: bool = False,
        force_refresh: bool = False,
    ) -> list[str]:
        if use_catalog:
            catalog = self.get_event_catalog(force_refresh=force_refresh)
            return catalog.get("events", [])
        return self.get_processor(
            event=None,
            start_time=start_time,
            end_time=end_time,
        ).get_event_names()
