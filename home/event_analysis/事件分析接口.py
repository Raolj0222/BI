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


class EventAnalysisAPI(EventsAnalysisBase):
    def build_event_analysis_table(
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
        return self.get_event_schema(
            event=event,
            start_time=start_time,
            end_time=end_time,
            filter_column=filter_column,
            filter_operator=filter_operator,
            filter_value=filter_value,
            filter_group=filter_group,
            user_filter_group=user_filter_group,
            use_catalog=True,
        )

    def aggregate_events_by_group(
        self,
        event: str | None,
        start_time: str | None,
        end_time: str | None,
        agg_column: str,
        agg_method: str,
        group_by: str | None = "event_date",
        filter_column: str | None = None,
        filter_operator: str | None = None,
        filter_value: str | None = None,
        filter_group: Any = None,
        user_filter_group: Any = None,
    ) -> pd.DataFrame:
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
            return pd.DataFrame(columns=["group_key", "value"])

        if agg_column not in events_df.columns:
            raise ValueError(f"\u805a\u5408\u5217\u4e0d\u5b58\u5728: {agg_column}")

        normalized_agg_method = agg_method.strip().lower()
        if normalized_agg_method not in self.supported_aggregations:
            raise ValueError(f"\u4e0d\u652f\u6301\u7684\u805a\u5408\u65b9\u5f0f: {agg_method}")

        events_df = events_df.copy()
        group_field = (group_by or "event_date").strip()
        if group_field == "event_date":
            events_df = events_df.dropna(subset=["event_time"])
            events_df["group_key"] = events_df["event_time"].dt.date.astype(str)
        elif group_field == "event_hour":
            events_df = events_df.dropna(subset=["event_time"])
            events_df["group_key"] = events_df["event_time"].dt.strftime("%Y-%m-%d %H:00")
        else:
            if group_field not in events_df.columns:
                raise ValueError(f"\u5206\u7ec4\u5b57\u6bb5\u4e0d\u5b58\u5728: {group_field}")
            events_df["group_key"] = events_df[group_field].astype("string")
            events_df = events_df.dropna(subset=["group_key"])

        aggregation_name = self.supported_aggregations[normalized_agg_method]
        return (
            events_df.groupby("group_key", dropna=False)[agg_column]
            .agg(aggregation_name)
            .reset_index(name="value")
            .sort_values("group_key")
            .reset_index(drop=True)
        )

    def handle(self, interface_name: str, **kwargs: Any) -> pd.DataFrame | list[str]:
        if interface_name == "\u4e8b\u4ef6\u5206\u6790":
            return self.build_event_analysis_table(
                event=kwargs.get("event"),
                start_time=kwargs.get("start_time"),
                end_time=kwargs.get("end_time"),
                filter_column=kwargs.get("filter_column"),
                filter_operator=kwargs.get("filter_operator"),
                filter_value=kwargs.get("filter_value"),
                filter_group=kwargs.get("filter_group"),
                user_filter_group=kwargs.get("user_filter_group"),
            )

        if interface_name == "\u7b5b\u9009\u6570\u636e":
            return self.aggregate_events_by_group(
                event=kwargs.get("event"),
                start_time=kwargs.get("start_time"),
                end_time=kwargs.get("end_time"),
                agg_column=kwargs["agg_column"],
                agg_method=kwargs["agg_method"],
                group_by=kwargs.get("group_by", "event_date"),
                filter_column=kwargs.get("filter_column"),
                filter_operator=kwargs.get("filter_operator"),
                filter_value=kwargs.get("filter_value"),
                filter_group=kwargs.get("filter_group"),
                user_filter_group=kwargs.get("user_filter_group"),
            )

        if interface_name == "\u4e8b\u4ef6\u5217\u8868":
            return self.list_event_names(
                start_time=kwargs.get("start_time"),
                end_time=kwargs.get("end_time"),
                use_catalog=True,
            )

        raise ValueError(f"\u4e0d\u652f\u6301\u7684\u63a5\u53e3\u53c2\u6570: {interface_name}")
