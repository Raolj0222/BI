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


class EventManagementAPI(EventsAnalysisBase):
    BASE_COLUMNS = {"event", "event_time", "user_id", "id"}

    def build_catalog_metadata(self, force_refresh: bool = False) -> dict[str, Any]:
        catalog = self.get_event_catalog(force_refresh=force_refresh)
        return {
            "updated_at": catalog.get("updated_at", ""),
            "refresh_interval_minutes": catalog.get("refresh_interval_minutes", self.DEFAULT_CATALOG_REFRESH_MINUTES),
        }

    def update_display_name(
        self,
        target_type: str,
        event: str,
        display_name: str,
        col_name: str | None = None,
    ) -> dict[str, Any]:
        normalized_target = str(target_type or "").strip().lower()
        if normalized_target == "event":
            return self.update_event_display_name(event_name=event, display_name=display_name)
        if normalized_target == "field":
            return self.update_field_display_name(
                event_name=event,
                col_name=col_name or "",
                display_name=display_name,
            )
        raise ValueError(f"Unsupported display name target: {target_type}")

    def build_event_attribute_table(
        self,
        event: str | None = None,
        start_time: str | None = None,
        end_time: str | None = None,
        force_refresh: bool = False,
    ) -> pd.DataFrame:
        if force_refresh:
            self.clear_caches()
        result_df = self.get_event_schema(
            event=event,
            start_time=start_time,
            end_time=end_time,
            use_catalog=True,
            force_refresh=force_refresh,
        )
        if result_df.empty:
            return pd.DataFrame(columns=["event", "col_name", "type", "display_name", "event_display_name"])

        result_df = result_df.loc[
            ~result_df["col_name"].isin(self.BASE_COLUMNS),
            ["event", "col_name", "type", "display_name", "event_display_name"],
        ].copy()
        return result_df.sort_values(["event", "col_name"]).reset_index(drop=True)

    def handle(self, interface_name: str, **kwargs: Any) -> pd.DataFrame | list[str]:
        if interface_name == "\u4e8b\u4ef6\u76ee\u5f55\u8bbe\u7f6e":
            return self.update_event_catalog_settings(
                refresh_interval_minutes=kwargs.get("refresh_interval_minutes", self.DEFAULT_CATALOG_REFRESH_MINUTES)
            )

        if interface_name == "\u4e8b\u4ef6\u76ee\u5f55\u4fe1\u606f":
            return self.build_catalog_metadata(force_refresh=bool(kwargs.get("force_refresh")))

        if interface_name == "\u66f4\u65b0\u663e\u793a\u540d":
            return self.update_display_name(
                target_type=kwargs.get("target_type", ""),
                event=kwargs.get("event", ""),
                col_name=kwargs.get("col_name"),
                display_name=kwargs.get("display_name", ""),
            )

        if interface_name == "\u4e8b\u4ef6\u5c5e\u6027\u5217\u8868":
            return self.build_event_attribute_table(
                event=kwargs.get("event"),
                start_time=kwargs.get("start_time"),
                end_time=kwargs.get("end_time"),
                force_refresh=bool(kwargs.get("force_refresh")),
            )

        if interface_name == "\u4e8b\u4ef6\u5217\u8868":
            if kwargs.get("force_refresh"):
                self.clear_caches()
            return self.list_event_names(
                start_time=kwargs.get("start_time"),
                end_time=kwargs.get("end_time"),
                use_catalog=True,
                force_refresh=bool(kwargs.get("force_refresh")),
            )

        raise ValueError(f"Unsupported interface name: {interface_name}")
