"""HR clock-in data fetcher with caching."""

import time
from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta

import psycopg2

import config

# Bangkok timezone (UTC+7)
_BKK = timezone(timedelta(hours=7))

_TODAY_QUERY = """
SELECT
    u.first_name,
    c.clock_in_time,
    c.status
FROM clock_ins c
JOIN users u ON c.user_id = u.id
-- DEBUG: using last Friday's data (change back to CURRENT_DATE for production)
WHERE c.date = (CURRENT_DATE AT TIME ZONE 'Asia/Bangkok')::date
    - ((EXTRACT(ISODOW FROM (CURRENT_DATE AT TIME ZONE 'Asia/Bangkok')::date)::int + 2) % 7)
ORDER BY c.clock_in_time DESC
"""

_WEEK_QUERY = """
SELECT
    c.date,
    EXTRACT(ISODOW FROM c.date)::int AS dow,
    COUNT(*) AS total,
    SUM(CASE WHEN c.status = 'on_time' THEN 1 ELSE 0 END) AS on_time,
    SUM(CASE WHEN c.status = 'late' THEN 1 ELSE 0 END) AS late
FROM clock_ins c
WHERE c.date >= date_trunc('week', CURRENT_DATE AT TIME ZONE 'Asia/Bangkok')::date
  AND c.date <  date_trunc('week', CURRENT_DATE AT TIME ZONE 'Asia/Bangkok')::date + 5
GROUP BY c.date
ORDER BY c.date
"""

_WEEK_RANGE_QUERY = """
SELECT
    date_trunc('week', CURRENT_DATE AT TIME ZONE 'Asia/Bangkok')::date AS mon,
    (date_trunc('week', CURRENT_DATE AT TIME ZONE 'Asia/Bangkok')::date + 4) AS fri
"""

_COUNT_USERS = "SELECT COUNT(*) FROM users"


# ── Today ──

@dataclass
class ClockInEntry:
    name: str
    time_str: str  # "HH:MM" in local time
    status: str  # "on_time" or "late"


@dataclass
class HRSnapshot:
    total_employees: int = 0
    clocked_in: int = 0
    on_time: int = 0
    late: int = 0
    leave: int = 0
    absent: int = 0
    latest: list[ClockInEntry] = field(default_factory=list)
    first_in: list[ClockInEntry] = field(default_factory=list)
    error: bool = False


# ── Weekly ──

@dataclass
class DaySummary:
    dow: int  # 1=Mon … 5=Fri
    count: int = 0
    on_time: int = 0
    late: int = 0


@dataclass
class WeeklySnapshot:
    date_label: str = ""  # e.g. "2-6 FEB"
    total_employees: int = 0
    days: list[DaySummary] = field(default_factory=list)  # up to 5
    week_on_time: int = 0
    week_late: int = 0
    error: bool = False


# ── Collector ──

class HRStatsCollector:
    def __init__(self, db_url: str = config.DB_URL, cache_ttl: float = config.HR_CACHE_TTL):
        self._db_url = db_url
        self._cache_ttl = cache_ttl
        self._today_cached: HRSnapshot | None = None
        self._today_ts: float = 0.0
        self._week_cached: WeeklySnapshot | None = None
        self._week_ts: float = 0.0

    # -- Today --

    def get_today(self) -> HRSnapshot:
        now = time.monotonic()
        if self._today_cached is not None and (now - self._today_ts) < self._cache_ttl:
            return self._today_cached
        self._today_cached = self._fetch_today()
        self._today_ts = now
        return self._today_cached

    def _fetch_today(self) -> HRSnapshot:
        try:
            conn = psycopg2.connect(self._db_url)
            try:
                with conn.cursor() as cur:
                    cur.execute(_COUNT_USERS)
                    total = cur.fetchone()[0]
                    cur.execute(_TODAY_QUERY)
                    rows = cur.fetchall()
            finally:
                conn.close()

            on_time = sum(1 for _, _, s in rows if s == "on_time")
            late = sum(1 for _, _, s in rows if s == "late")
            leave = sum(1 for _, _, s in rows if s == "leave")
            absent = max(0, total - on_time - late - leave)

            latest = []
            for name, clock_time, status in rows[:3]:
                utc_dt = clock_time.replace(tzinfo=timezone.utc)
                local_dt = utc_dt.astimezone(_BKK)
                latest.append(ClockInEntry(
                    name=name,
                    time_str=local_dt.strftime("%H:%M"),
                    status=status,
                ))

            # First 5 to arrive (rows is DESC, so reverse)
            first_in = []
            for name, clock_time, status in reversed(rows):
                if len(first_in) >= 5:
                    break
                utc_dt = clock_time.replace(tzinfo=timezone.utc)
                local_dt = utc_dt.astimezone(_BKK)
                first_in.append(ClockInEntry(
                    name=name,
                    time_str=local_dt.strftime("%H:%M"),
                    status=status,
                ))

            return HRSnapshot(
                total_employees=total,
                clocked_in=on_time + late,
                on_time=on_time,
                late=late,
                leave=leave,
                absent=absent,
                latest=latest,
                first_in=first_in,
            )
        except Exception as e:
            print(f"HR DB error (today): {e}")
            if self._today_cached is not None:
                return self._today_cached
            return HRSnapshot(error=True)

    # -- Weekly --

    def get_weekly(self) -> WeeklySnapshot:
        now = time.monotonic()
        if self._week_cached is not None and (now - self._week_ts) < self._cache_ttl:
            return self._week_cached
        self._week_cached = self._fetch_weekly()
        self._week_ts = now
        return self._week_cached

    def _fetch_weekly(self) -> WeeklySnapshot:
        try:
            conn = psycopg2.connect(self._db_url)
            try:
                with conn.cursor() as cur:
                    cur.execute(_COUNT_USERS)
                    total = cur.fetchone()[0]

                    cur.execute(_WEEK_RANGE_QUERY)
                    mon, fri = cur.fetchone()

                    cur.execute(_WEEK_QUERY)
                    rows = cur.fetchall()
            finally:
                conn.close()

            # Build day map (dow 1-5)
            day_map: dict[int, DaySummary] = {}
            for _date, dow, count, on_time, late in rows:
                day_map[dow] = DaySummary(dow=dow, count=count, on_time=on_time, late=late)

            # Ensure all 5 weekdays present (empty if no data)
            days = []
            for d in range(1, 6):
                days.append(day_map.get(d, DaySummary(dow=d)))

            week_on_time = sum(ds.on_time for ds in days)
            week_late = sum(ds.late for ds in days)

            date_label = f"{mon.day}-{fri.day} {mon.strftime('%b').upper()}"

            return WeeklySnapshot(
                date_label=date_label,
                total_employees=total,
                days=days,
                week_on_time=week_on_time,
                week_late=week_late,
            )
        except Exception as e:
            print(f"HR DB error (weekly): {e}")
            if self._week_cached is not None:
                return self._week_cached
            return WeeklySnapshot(error=True)
