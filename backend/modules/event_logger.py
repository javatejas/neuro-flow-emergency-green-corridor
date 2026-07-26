import csv
import threading
from collections import Counter
from datetime import datetime
from pathlib import Path


class EventLogger:
    FIELDNAMES = [
        "event_id", "date", "detected_at", "lane",
        "visual_confirmed", "siren_detected", "siren_confidence",
        "authorization_mode", "authorized_at", "green_at",
        "ambulance_exit_at", "completed_at",
        "corridor_duration_seconds",
        "total_event_duration_seconds", "status",
    ]

    def __init__(self, csv_path=None):
        if csv_path is None:
            backend_dir = Path(__file__).resolve().parents[1]
            csv_path = backend_dir / "logs" / "emergency_events.csv"

        self.csv_path = Path(csv_path)
        self.csv_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._current_event = None
        self._ensure_csv_exists()

    @staticmethod
    def _now():
        return datetime.now()

    @staticmethod
    def _format_datetime(value):
        return "" if value is None else value.strftime(
            "%Y-%m-%d %H:%M:%S.%f"
        )[:-3]

    @staticmethod
    def _parse_datetime(value):
        if not value:
            return None
        try:
            return datetime.fromisoformat(value)
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _safe_float(value):
        try:
            return float(value)
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _average(values):
        return round(sum(values) / len(values), 2) if values else None

    @staticmethod
    def _duration(start, end):
        if start is None or end is None:
            return ""
        return round(max(0.0, (end - start).total_seconds()), 2)

    def _ensure_csv_exists(self):
        if self.csv_path.exists() and self.csv_path.stat().st_size > 0:
            return

        with self.csv_path.open("w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, fieldnames=self.FIELDNAMES)
            writer.writeheader()

    def _read_rows_unlocked(self):
        if not self.csv_path.exists():
            return []

        with self.csv_path.open("r", newline="", encoding="utf-8") as file:
            return list(csv.DictReader(file))

    def _make_event_id(self, timestamp):
        milliseconds = timestamp.microsecond // 1000
        return f"EVT-{timestamp:%Y%m%d-%H%M%S}-{milliseconds:03d}"

    def start_event(
        self,
        lane,
        visual_confirmed,
        siren_detected,
        siren_confidence,
        authorization_mode,
        detected_at=None,
    ):
        with self._lock:
            if self._current_event is not None:
                return self._current_event["event_id"]

            authorized_at = self._now()
            detected_at = detected_at or authorized_at
            event_id = self._make_event_id(authorized_at)

            self._current_event = {
                "event_id": event_id,
                "detected_at": detected_at,
                "lane": lane or "UNKNOWN",
                "visual_confirmed": bool(visual_confirmed),
                "siren_detected": bool(siren_detected),
                "siren_confidence": round(
                    float(siren_confidence or 0.0), 3
                ),
                "authorization_mode": authorization_mode,
                "authorized_at": authorized_at,
                "green_at": None,
                "ambulance_exit_at": None,
            }

            return event_id

    def mark_green(self):
        with self._lock:
            if self._current_event is None:
                return False
            if self._current_event["green_at"] is None:
                self._current_event["green_at"] = self._now()
            return True

    def mark_exit(self):
        with self._lock:
            if self._current_event is None:
                return False
            if self._current_event["ambulance_exit_at"] is None:
                self._current_event["ambulance_exit_at"] = self._now()
            return True

    def complete_event(self, status="COMPLETED"):
        with self._lock:
            if self._current_event is None:
                return None

            completed_at = self._now()
            event = self._current_event
            corridor_end = event["ambulance_exit_at"] or completed_at

            row = {
                "event_id": event["event_id"],
                "date": event["authorized_at"].strftime("%Y-%m-%d"),
                "detected_at": self._format_datetime(event["detected_at"]),
                "lane": event["lane"],
                "visual_confirmed": event["visual_confirmed"],
                "siren_detected": event["siren_detected"],
                "siren_confidence": event["siren_confidence"],
                "authorization_mode": event["authorization_mode"],
                "authorized_at": self._format_datetime(
                    event["authorized_at"]
                ),
                "green_at": self._format_datetime(event["green_at"]),
                "ambulance_exit_at": self._format_datetime(
                    event["ambulance_exit_at"]
                ),
                "completed_at": self._format_datetime(completed_at),
                "corridor_duration_seconds": self._duration(
                    event["green_at"], corridor_end
                ),
                "total_event_duration_seconds": self._duration(
                    event["detected_at"], completed_at
                ),
                "status": status,
            }

            with self.csv_path.open("a", newline="", encoding="utf-8") as file:
                csv.DictWriter(
                    file, fieldnames=self.FIELDNAMES
                ).writerow(row)

            self._current_event = None
            return row

    def abort_event(self, status="APPLICATION_STOPPED"):
        return self.complete_event(status=status)

    def get_current_event(self):
        with self._lock:
            if self._current_event is None:
                return None

            event = self._current_event
            return {
                "event_id": event["event_id"],
                "lane": event["lane"],
                "detected_at": self._format_datetime(event["detected_at"]),
                "authorized_at": self._format_datetime(
                    event["authorized_at"]
                ),
                "green_at": self._format_datetime(event["green_at"]),
                "ambulance_exit_at": self._format_datetime(
                    event["ambulance_exit_at"]
                ),
                "status": "IN_PROGRESS",
            }

    def get_recent_events(self, limit=20):
        limit = max(1, min(int(limit), 200))
        with self._lock:
            rows = self._read_rows_unlocked()
        return rows[-limit:][::-1]

    def get_analytics(self, recent_limit=8):
        recent_limit = max(1, min(int(recent_limit), 50))

        with self._lock:
            rows = self._read_rows_unlocked()

        response_times = []
        corridor_times = []
        total_times = []
        siren_scores = []
        lane_counts = Counter()
        enriched_rows = []

        for row in rows:
            lane = (row.get("lane") or "UNKNOWN").upper()
            if lane != "UNKNOWN":
                lane_counts[lane] += 1

            detected_at = self._parse_datetime(row.get("detected_at"))
            green_at = self._parse_datetime(row.get("green_at"))

            response_time = None
            if detected_at and green_at:
                response_time = round(
                    max(0.0, (green_at - detected_at).total_seconds()),
                    2
                )
                response_times.append(response_time)

            corridor = self._safe_float(
                row.get("corridor_duration_seconds")
            )
            total = self._safe_float(
                row.get("total_event_duration_seconds")
            )
            siren = self._safe_float(row.get("siren_confidence"))

            if corridor is not None:
                corridor_times.append(corridor)
            if total is not None:
                total_times.append(total)
            if siren is not None:
                siren_scores.append(siren)

            enriched = dict(row)
            enriched["response_time_seconds"] = response_time
            enriched_rows.append(enriched)

        total_events = len(rows)
        completed_events = sum(
            1 for row in rows if row.get("status") == "COMPLETED"
        )

        most_active_lane = (
            lane_counts.most_common(1)[0][0]
            if lane_counts else "—"
        )

        return {
            "total_events": total_events,
            "completed_events": completed_events,
            "incomplete_events": total_events - completed_events,
            "success_rate_percent": round(
                completed_events * 100 / total_events, 1
            ) if total_events else 0.0,
            "average_response_time_seconds": self._average(
                response_times
            ),
            "average_corridor_duration_seconds": self._average(
                corridor_times
            ),
            "average_total_event_duration_seconds": self._average(
                total_times
            ),
            "average_siren_confidence_percent": round(
                self._average(siren_scores) * 100, 1
            ) if siren_scores else None,
            "most_active_lane": most_active_lane,
            "lane_counts": dict(lane_counts),
            "recent_events": enriched_rows[-recent_limit:][::-1],
        }