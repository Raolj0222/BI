from typing import Any

import pandas as pd

from 数据库连接 import EventsProcessor


class EventsAPI:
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

    def get_processor(
        self,
        event: str | None = None,
        start_time: str | None = None,
        end_time: str | None = None,
    ) -> EventsProcessor:
        return EventsProcessor(
            event=event,
            start_time=start_time,
            end_time=end_time,
        )

    def infer_series_type(self, series: pd.Series) -> str:
        if series.name == "id":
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

    def build_event_analysis_table(
        self,
        event: str | None = None,
        start_time: str | None = None,
        end_time: str | None = None,
    ) -> pd.DataFrame:
        events_df = self.get_processor(
            event=event,
            start_time=start_time,
            end_time=end_time,
        ).get_events_with_props_columns()

        if events_df.empty:
            return pd.DataFrame(columns=["event", "col_name", "type", "reason"])

        records: list[dict[str, Any]] = []
        for event_name, group in events_df.groupby("event", dropna=False):
            for column in group.columns:
                if column == "event":
                    continue
                field_type = self.infer_series_type(group[column])
                records.append(
                    {
                        "event": event_name,
                        "col_name": column,
                        "type": field_type,
                        "reason": self.get_reasons_by_type(field_type),
                    }
                )

        return pd.DataFrame(records)

    def aggregate_events_by_date(
        self,
        event: str | None,
        start_time: str | None,
        end_time: str | None,
        agg_column: str,
        agg_method: str,
    ) -> pd.DataFrame:
        events_df = self.get_processor(
            event=event,
            start_time=start_time,
            end_time=end_time,
        ).get_events_with_props_columns()

        if events_df.empty:
            return pd.DataFrame(columns=["event_date", "value"])

        if agg_column not in events_df.columns:
            raise ValueError(f"聚合列不存在: {agg_column}")

        normalized_agg_method = agg_method.strip().lower()
        if normalized_agg_method not in self.supported_aggregations:
            raise ValueError(f"不支持的聚合方式: {agg_method}")

        events_df = events_df.copy()
        events_df["event_time"] = pd.to_datetime(events_df["event_time"], errors="coerce")
        events_df = events_df.dropna(subset=["event_time"])
        events_df["event_date"] = events_df["event_time"].dt.date

        aggregation_name = self.supported_aggregations[normalized_agg_method]
        result_df = (
            events_df.groupby("event_date", dropna=False)[agg_column]
            .agg(aggregation_name)
            .reset_index(name="value")
            .sort_values("event_date")
            .reset_index(drop=True)
        )
        return result_df

    def handle(self, interface_name: str, **kwargs: Any) -> pd.DataFrame:
        if interface_name == "事件分析":
            return self.build_event_analysis_table(
                event=kwargs.get("event"),
                start_time=kwargs.get("start_time"),
                end_time=kwargs.get("end_time"),
            )

        if interface_name == "筛选数据":
            return self.aggregate_events_by_date(
                event=kwargs.get("event"),
                start_time=kwargs.get("start_time"),
                end_time=kwargs.get("end_time"),
                agg_column=kwargs["agg_column"],
                agg_method=kwargs["agg_method"],
            )

        raise ValueError(f"不支持的接口参数: {interface_name}")


if __name__ == "__main__":
    api = EventsAPI()
    result = api.handle(
        "筛选数据",
        event="deposit",
        start_time="2026-01-01 00:00:00",
        end_time="2026-03-11 23:59:59",
        agg_column="id",
        agg_method="count",
    )
    print(result.head())
