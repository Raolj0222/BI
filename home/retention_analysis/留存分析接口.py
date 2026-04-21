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


class RetentionAnalysisAPI(EventsAnalysisBase):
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

    def calculate_retention(
        self,
        start_event: str,
        end_event: str,
        start_time: str | None = None,
        end_time: str | None = None,
        max_day: int = 30,
        start_filter_column: str | None = None,
        start_filter_operator: str | None = None,
        start_filter_value: str | None = None,
        end_filter_column: str | None = None,
        end_filter_operator: str | None = None,
        end_filter_value: str | None = None,
        start_filter_group: Any = None,
        end_filter_group: Any = None,
        user_filter_group: Any = None,
    ) -> pd.DataFrame:
        user_key = self.USER_KEY
        max_day = max(0, min(int(max_day), 30))
        events_df = self.get_processed_events(
            event=None,
            start_time=start_time,
            end_time=end_time,
            user_filter_group=user_filter_group,
        )

        if events_df.empty:
            return pd.DataFrame(
                columns=["cohort_date", "day_offset", "retention_rate", "retained_users", "cohort_users"]
            )

        filtered_df = events_df.dropna(subset=["event_time"]).copy()
        filtered_df["event_date"] = filtered_df["event_time"].dt.normalize()

        start_df = filtered_df.loc[filtered_df["event"] == start_event].copy()
        end_df = filtered_df.loc[filtered_df["event"] == end_event].copy()

        start_df = self.filter_events_by_condition(
            start_df,
            filter_column=start_filter_column,
            filter_operator=start_filter_operator,
            filter_value=start_filter_value,
        )
        start_df = self.apply_filter_group(start_df, start_filter_group)
        end_df = self.filter_events_by_condition(
            end_df,
            filter_column=end_filter_column,
            filter_operator=end_filter_operator,
            filter_value=end_filter_value,
        )
        end_df = self.apply_filter_group(end_df, end_filter_group)
        start_df = start_df[[user_key, "event_date"]].copy()
        end_df = end_df[[user_key, "event_date"]].copy()

        if start_df.empty:
            return pd.DataFrame(
                columns=["cohort_date", "day_offset", "retention_rate", "retained_users", "cohort_users"]
            )

        start_users = start_df.groupby(user_key, as_index=False)["event_date"].min()
        start_users["cohort_date"] = start_users["event_date"].dt.strftime("%Y-%m-%d")

        if end_df.empty:
            records = []
            cohort_sizes = (
                start_users.groupby("cohort_date")[user_key]
                .nunique()
                .to_dict()
            )
            for cohort_date, cohort_users in cohort_sizes.items():
                for day in range(max_day + 1):
                    records.append(
                        {
                            "cohort_date": cohort_date,
                            "day_offset": day,
                            "retention_rate": 0.0,
                            "retained_users": 0,
                            "cohort_users": int(cohort_users),
                        }
                    )
            return pd.DataFrame(records)

        end_users = end_df.drop_duplicates(subset=[user_key, "event_date"])
        merged_df = start_users.merge(end_users, on=user_key, how="left", suffixes=("_start", "_end"))
        merged_df["day_offset"] = (merged_df["event_date_end"] - merged_df["event_date_start"]).dt.days
        merged_df = merged_df.dropna(subset=["day_offset"])
        merged_df = merged_df[
            (merged_df["day_offset"] >= 0) &
            (merged_df["day_offset"] <= max_day)
        ]

        retained_counts = (
            merged_df.drop_duplicates(subset=[user_key, "cohort_date", "day_offset"])
            .groupby(["cohort_date", "day_offset"])[user_key]
            .nunique()
            .to_dict()
        )

        cohort_sizes = (
            start_users.groupby("cohort_date")[user_key]
            .nunique()
            .to_dict()
        )

        records = []
        for cohort_date, cohort_users in sorted(cohort_sizes.items()):
            for day in range(max_day + 1):
                retained_users = int(retained_counts.get((cohort_date, day), 0))
                retention_rate = retained_users / cohort_users if cohort_users else 0.0
                records.append(
                    {
                        "cohort_date": cohort_date,
                        "day_offset": day,
                        "retention_rate": retention_rate,
                        "retained_users": retained_users,
                        "cohort_users": int(cohort_users),
                    }
                )
        return pd.DataFrame(records)

    def handle(self, interface_name: str, **kwargs: Any) -> pd.DataFrame | list[str]:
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

        if interface_name == "留存分析":
            return self.calculate_retention(
                start_event=kwargs["start_event"],
                end_event=kwargs["end_event"],
                start_time=kwargs.get("start_time"),
                end_time=kwargs.get("end_time"),
                max_day=kwargs.get("max_day", 30),
                start_filter_column=kwargs.get("start_filter_column"),
                start_filter_operator=kwargs.get("start_filter_operator"),
                start_filter_value=kwargs.get("start_filter_value"),
                end_filter_column=kwargs.get("end_filter_column"),
                end_filter_operator=kwargs.get("end_filter_operator"),
                end_filter_value=kwargs.get("end_filter_value"),
                start_filter_group=kwargs.get("start_filter_group"),
                end_filter_group=kwargs.get("end_filter_group"),
                user_filter_group=kwargs.get("user_filter_group"),
            )

        raise ValueError(f"不支持的接口参数: {interface_name}")
