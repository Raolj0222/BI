from typing import Any

import pandas as pd

from home.数据库连接 import EventsProcessor


class EventsAnalysisAPI:
    def __init__(
        self,
        event: str | None = None,
        start_time: str | None = None,
        end_time: str | None = None,
    ):
        self.processor = EventsProcessor(
            event=event,
            start_time=start_time,
            end_time=end_time,
        )

    def infer_series_type(self, series: pd.Series) -> str:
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
            "number": ["sum", "avg", "max", "min"],
            "datetime": ["max", "min", "count"],
            "bool": ["count", "nunique"],
            "string": ["count", "nunique"],
            "unknown": ["count"],
        }
        return reasons_map.get(field_type, ["count"])

    def build_event_analysis_table(self) -> pd.DataFrame:
        events_df = self.processor.get_events_with_props_columns()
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

    def handle(self, interface_name: str) -> pd.DataFrame:
        if interface_name == "事件分析":
            return self.build_event_analysis_table()
        raise ValueError(f"不支持的接口参数: {interface_name}")


if __name__ == "__main__":
    api = EventsAnalysisAPI()
    result = api.handle("事件分析")
    print(result.head())
