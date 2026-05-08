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


class FunnelAnalysisAPI(EventsAnalysisBase):
    def build_field_schema(
        self,
        event: str | None = None,
        start_time: str | None = None,
        end_time: str | None = None,
        filter_column: str | None = None,
        filter_operator: str | None = None,
        filter_value: str | None = None,
    ) -> pd.DataFrame:
        return self.get_event_schema(
            event=event,
            start_time=start_time,
            end_time=end_time,
            filter_column=filter_column,
            filter_operator=filter_operator,
            filter_value=filter_value,
            use_catalog=True,
        )

    def _normalize_steps(self, steps: list[dict[str, Any]]) -> list[dict[str, Any]]:
        normalized: list[dict[str, Any]] = []
        for index, step in enumerate(steps, start=1):
            event_name = str(step.get("event") or "").strip()
            if not event_name:
                continue
            normalized.append(
                {
                    "step_key": str(step.get("step_key") or f"step_{index}"),
                    "step_name": str(step.get("step_name") or f"步骤{index}"),
                    "event": event_name,
                    "filter_column": str(step.get("filter_column") or "").strip(),
                    "filter_operator": str(step.get("filter_operator") or "=").strip(),
                    "filter_value": str(step.get("filter_value") or ""),
                    "filter_group": step.get("filter_group"),
                }
            )
        return normalized

    def _find_next_step_time(
        self,
        user_events: pd.DataFrame,
        event_name: str,
        after_time: pd.Timestamp,
        deadline: pd.Timestamp,
        filter_column: str,
        filter_operator: str,
        filter_value: str,
        filter_group: Any = None,
    ) -> pd.Timestamp | None:
        candidates = user_events[
            (user_events["event"] == event_name)
            & (user_events["event_time"] > after_time)
            & (user_events["event_time"] <= deadline)
        ].copy()
        candidates = self.filter_events_by_condition(
            candidates,
            filter_column=filter_column or None,
            filter_operator=filter_operator or None,
            filter_value=filter_value if filter_value != "" else None,
        )
        candidates = self.apply_filter_group(candidates, filter_group)
        if candidates.empty:
            return None
        return candidates["event_time"].min()

    def _get_first_step_candidates(
        self,
        user_events: pd.DataFrame,
        first_step: dict[str, Any],
    ) -> pd.DataFrame:
        candidates = user_events[user_events["event"] == first_step["event"]].copy()
        candidates = self.filter_events_by_condition(
            candidates,
            filter_column=first_step["filter_column"] or None,
            filter_operator=first_step["filter_operator"] or None,
            filter_value=first_step["filter_value"] if first_step["filter_value"] != "" else None,
        )
        candidates = self.apply_filter_group(candidates, first_step.get("filter_group"))
        if candidates.empty:
            return candidates
        return candidates.sort_values("event_time")

    def _calculate_user_progress(
        self,
        user_events: pd.DataFrame,
        normalized_steps: list[dict[str, Any]],
        window_delta: pd.Timedelta,
    ) -> tuple[int, pd.Timestamp | None]:
        first_step = normalized_steps[0]
        first_candidates = self._get_first_step_candidates(user_events, first_step)
        if first_candidates.empty:
            return 0, None

        best_reached_count = 0
        best_start_time: pd.Timestamp | None = None
        for candidate in first_candidates.itertuples(index=False):
            current_time = candidate.event_time
            reached_count = 1
            for step in normalized_steps[1:]:
                deadline = current_time + window_delta
                next_time = self._find_next_step_time(
                    user_events=user_events,
                    event_name=step["event"],
                    after_time=current_time,
                    deadline=deadline,
                    filter_column=step["filter_column"],
                    filter_operator=step["filter_operator"],
                    filter_value=step["filter_value"],
                    filter_group=step.get("filter_group"),
                )
                if next_time is None:
                    break
                reached_count += 1
                current_time = next_time

            if reached_count > best_reached_count:
                best_reached_count = reached_count
                best_start_time = candidate.event_time
            elif reached_count == best_reached_count and best_start_time is not None and candidate.event_time < best_start_time:
                best_start_time = candidate.event_time

            if best_reached_count == len(normalized_steps):
                break

        return best_reached_count, best_start_time

    def calculate_funnel(
        self,
        steps: list[dict[str, Any]],
        start_time: str | None = None,
        end_time: str | None = None,
        window_value: int = 7,
        window_unit: str = "day",
        user_filter_group: Any = None,
    ) -> dict[str, list[dict[str, Any]]]:
        user_key = self.USER_KEY
        normalized_steps = self._normalize_steps(steps)
        if len(normalized_steps) < 2:
            return {"summary": [], "daily": []}

        window_value = max(0, int(window_value))
        unit_alias = {
            "minute": "minutes",
            "minutes": "minutes",
            "hour": "hours",
            "hours": "hours",
            "day": "days",
            "days": "days",
        }
        normalized_unit = unit_alias.get(str(window_unit).strip().lower(), "days")
        window_delta = pd.Timedelta(**{normalized_unit: window_value})
        events_df = self.get_processed_events(
            event=None,
            start_time=start_time,
            end_time=end_time,
            user_filter_group=user_filter_group,
        )
        if events_df.empty:
            return {"summary": [], "daily": []}

        if user_key not in events_df.columns:
            raise ValueError(f"processed events missing user key column: {user_key}")

        events_df = events_df.dropna(subset=["event_time"]).copy()
        if events_df.empty:
            return {"summary": [], "daily": []}
        events_df["event_time"] = pd.to_datetime(events_df["event_time"], errors="coerce")
        events_df[user_key] = events_df[user_key].astype("string").str.strip()
        events_df = events_df[
            events_df[user_key].notna() &
            (events_df[user_key] != "")
        ]
        events_df = events_df.dropna(subset=["event_time"]).sort_values([user_key, "event_time"])
        if events_df.empty:
            return {"summary": [], "daily": []}

        progress_rows: list[dict[str, Any]] = []
        for current_user_id, user_events in events_df.groupby(user_key, sort=False):
            reached_count, start_time_value = self._calculate_user_progress(
                user_events=user_events.copy(),
                normalized_steps=normalized_steps,
                window_delta=window_delta,
            )
            if reached_count <= 0 or start_time_value is None:
                continue

            progress_rows.append(
                {
                    user_key: current_user_id,
                    "cohort_date": start_time_value.strftime("%Y-%m-%d"),
                    "reached_count": reached_count,
                }
            )

        progress_df = pd.DataFrame(progress_rows)
        if progress_df.empty:
            return {"summary": [], "daily": []}

        base_users = int(progress_df[user_key].nunique())
        summary_records: list[dict[str, Any]] = []
        for index, step in enumerate(normalized_steps, start=1):
            reached_users = int(progress_df.loc[progress_df["reached_count"] >= index, user_key].nunique())
            summary_records.append(
                {
                    "step_index": index,
                    "step_name": step["step_name"],
                    "event": step["event"],
                    "users": reached_users,
                    "rate": (reached_users / base_users) if base_users else 0.0,
                }
            )

        cohort_sizes = progress_df.groupby("cohort_date")[user_key].nunique().to_dict()
        daily_records: list[dict[str, Any]] = []
        for cohort_date, cohort_users in sorted(cohort_sizes.items()):
            cohort_df = progress_df[progress_df["cohort_date"] == cohort_date]
            for index, step in enumerate(normalized_steps, start=1):
                reached_users = int(cohort_df.loc[cohort_df["reached_count"] >= index, user_key].nunique())
                daily_records.append(
                    {
                        "cohort_date": cohort_date,
                        "step_index": index,
                        "step_name": step["step_name"],
                        "event": step["event"],
                        "users": reached_users,
                        "base_users": int(cohort_users),
                        "rate": (reached_users / cohort_users) if cohort_users else 0.0,
                    }
                )

        return {"summary": summary_records, "daily": daily_records}

    def handle(self, interface_name: str, **kwargs: Any) -> pd.DataFrame | list[str] | dict[str, list[dict[str, Any]]]:
        if interface_name == "事件列表":
            return self.list_event_names(
                start_time=kwargs.get("start_time"),
                end_time=kwargs.get("end_time"),
                use_catalog=True,
            )

        if interface_name == "字段列表":
            return self.build_field_schema(
                event=kwargs.get("event"),
                start_time=kwargs.get("start_time"),
                end_time=kwargs.get("end_time"),
                filter_column=kwargs.get("filter_column"),
                filter_operator=kwargs.get("filter_operator"),
                filter_value=kwargs.get("filter_value"),
            )

        if interface_name == "漏斗分析":
            return self.calculate_funnel(
                steps=kwargs.get("steps", []),
                start_time=kwargs.get("start_time"),
                end_time=kwargs.get("end_time"),
                window_value=kwargs.get("window_value", 7),
                window_unit=kwargs.get("window_unit", "day"),
                user_filter_group=kwargs.get("user_filter_group"),
            )

        raise ValueError(f"不支持的接口参数: {interface_name}")
