from __future__ import annotations

from typing import Any, Dict, List

from psycopg.rows import dict_row

from app.config import Settings
from app.db import runtime_connection
from app.repositories.base import get_investigation


class BehaviorRepository:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def list_for_investigation(self, investigation_id: str) -> List[Dict[str, Any]]:
        with runtime_connection(self._settings) as connection:
            investigation = get_investigation(connection, investigation_id)
            with connection.cursor(row_factory=dict_row) as cursor:
                cursor.execute(
                    """
                    SELECT
                        spec.spec_id AS observation_id,
                        spec.analysis_kind,
                        spec.metric_key,
                        expected.observed_start,
                        expected.observed_end,
                        expected.comparison_start,
                        expected.comparison_end,
                        expected.metric_value,
                        expected.comparison_value,
                        expected.delta_absolute,
                        expected.delta_relative,
                        spec.funnel_from,
                        spec.funnel_to,
                        spec.output_scope AS segment,
                        expected.collected_at,
                        spec.data_snapshot_version,
                        spec.limitations,
                        spec.numerator_event,
                        spec.comparison_numerator_event,
                        spec.denominator_event,
                        spec.observed_filters,
                        spec.comparison_filters
                    FROM runtime.behavior_analysis_specs AS spec
                    JOIN runtime.behavior_observations AS expected
                      ON expected.observation_id = spec.spec_id
                    WHERE spec.data_snapshot_version = %s
                    ORDER BY spec.spec_id
                    """,
                    (investigation["data_snapshot_version"],),
                )
                specs = [dict(row) for row in cursor.fetchall()]

            for spec in specs:
                observed = self._count_events(
                    connection,
                    investigation["data_snapshot_version"],
                    investigation["observation_start"],
                    investigation["observation_end"],
                    spec["numerator_event"],
                    spec["denominator_event"],
                    spec["observed_filters"],
                )
                comparison = self._count_events(
                    connection,
                    investigation["data_snapshot_version"],
                    investigation["comparison_start"],
                    investigation["comparison_end"],
                    spec["comparison_numerator_event"],
                    spec["denominator_event"],
                    spec["comparison_filters"],
                )
                spec["numerator"], spec["denominator"] = observed
                spec["comparison_numerator"], spec["comparison_denominator"] = comparison
            return specs

    @staticmethod
    def _count_events(
        connection: Any,
        snapshot_version: str,
        window_start: Any,
        window_end: Any,
        numerator_event: str,
        denominator_event: str,
        filters: Dict[str, Any],
    ) -> Any:
        parameters = {
            "snapshot_version": snapshot_version,
            "window_start": window_start,
            "window_end": window_end,
            "numerator_event": numerator_event,
            "denominator_event": denominator_event,
            "platform": filters.get("platform"),
            "app_version": filters.get("app_version"),
            "regions": filters.get("regions"),
            "os_versions": filters.get("os_versions"),
            "user_group": filters.get("user_group"),
        }
        with connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                """
                SELECT
                    count(DISTINCT user_id) FILTER (
                        WHERE event_name = %(numerator_event)s
                    ) AS numerator,
                    count(DISTINCT user_id) FILTER (
                        WHERE event_name = %(denominator_event)s
                    ) AS denominator
                FROM runtime.product_events
                WHERE data_snapshot_version = %(snapshot_version)s
                  AND occurred_at >= %(window_start)s
                  AND occurred_at < %(window_end)s
                  AND event_name IN (%(numerator_event)s, %(denominator_event)s)
                  AND (%(platform)s::text IS NULL OR platform = %(platform)s::text)
                  AND (%(app_version)s::text IS NULL OR app_version = %(app_version)s::text)
                  AND (%(regions)s::text[] IS NULL OR region = ANY(%(regions)s::text[]))
                  AND (%(os_versions)s::text[] IS NULL OR os_version = ANY(%(os_versions)s::text[]))
                  AND (%(user_group)s::text IS NULL OR user_group = %(user_group)s::text)
                """,
                parameters,
            )
            row = cursor.fetchone()
        return int(row["numerator"]), int(row["denominator"])
