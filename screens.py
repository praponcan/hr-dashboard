"""Screens for the Pixoo64 HR dashboard."""

import base64
import json
import math
import time
from datetime import datetime, timezone, timedelta

import requests
from pixoo import Pixoo

import config
from hr_stats import HRStatsCollector

_BKK = timezone(timedelta(hours=7))
_MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN",
           "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]


# ── Drawing helpers ──

def _text(pixoo: Pixoo, text: str, x: int, y: int, r: int, g: int, b: int) -> None:
    pixoo.draw_text_at_location_rgb(text, x, y, r, g, b)


def _pixel(pixoo: Pixoo, x: int, y: int, r: int, g: int, b: int) -> None:
    pixoo.draw_filled_rectangle_from_top_left_to_bottom_right_rgb(x, y, x, y, r, g, b)


def _separator(pixoo: Pixoo, y: int) -> None:
    pixoo.draw_line_from_start_to_stop_rgb(0, y, 63, y, *config.COLOR_GRAY)


def _bar(pixoo: Pixoo, percent: float, y: int, color: tuple[int, int, int],
         x_start: int = 1, x_end: int = 62, height: int = 3) -> None:
    bar_bottom = y + height - 1
    pixoo.draw_filled_rectangle_from_top_left_to_bottom_right_rgb(
        x_start, y, x_end, bar_bottom, *config.COLOR_DARK_GRAY
    )
    fill_width = int((x_end - x_start) * min(percent, 100) / 100)
    if fill_width > 0:
        pixoo.draw_filled_rectangle_from_top_left_to_bottom_right_rgb(
            x_start, y, x_start + fill_width, bar_bottom, *color
        )


def _center_x(text: str, area_x: int, area_w: int) -> int:
    """Return x to center text within an area."""
    return area_x + (area_w - len(text) * 4) // 2


def _send_animation(pixoo: Pixoo, frames: list[list[int]], speed_ms: int) -> None:
    """Send multi-frame animation to Pixoo for internal looping."""
    if pixoo.simulated:
        pixoo._Pixoo__buffer = list(frames[0])
        pixoo.push()
        return

    url = f'http://{pixoo.ip_address}/post'
    pic_num = len(frames)

    pixoo._Pixoo__counter += 1
    if pixoo.refresh_connection_automatically and pixoo._Pixoo__counter >= pixoo._Pixoo__refresh_counter_limit:
        pixoo._Pixoo__reset_counter()
        pixoo._Pixoo__counter = 1

    pic_id = pixoo._Pixoo__counter

    for offset, frame_buffer in enumerate(frames):
        response = requests.post(url, json.dumps({
            'Command': 'Draw/SendHttpGif',
            'PicNum': pic_num,
            'PicWidth': pixoo.size,
            'PicOffset': offset,
            'PicID': pic_id,
            'PicSpeed': speed_ms,
            'PicData': base64.b64encode(bytearray(frame_buffer)).decode(),
        }))
        data = response.json()
        if data['error_code'] != 0:
            print(f'Animation frame {offset} error: {data}')


def _stat_square(pixoo: Pixoo, x: int, y: int, w: int, h: int,
                 label: str, value: int, color: tuple[int, int, int]) -> None:
    """Draw a stat card: dark background, colored label, white number."""
    pixoo.draw_filled_rectangle_from_top_left_to_bottom_right_rgb(
        x, y, x + w - 1, y + h - 1, 20, 20, 35
    )
    _text(pixoo, label, _center_x(label, x, w), y + 5, *color)
    val_str = str(value)
    _text(pixoo, val_str, _center_x(val_str, x, w), y + 13, 255, 255, 255)


# ── LSC Logo (retro 80s/90s) ──

_LOGO_SIZE = 13  # equal-sided square, fills header height (y=0..12)


def _perimeter_pos(step: int, size: int) -> tuple[int, int]:
    """Return (x, y) for a position along the square perimeter."""
    s = size - 1
    step = step % (4 * s)
    if step <= s:
        return (step, 0)
    elif step <= 2 * s:
        return (s, step - s)
    elif step <= 3 * s:
        return (3 * s - step, s)
    else:
        return (0, 4 * s - step)


def _draw_logo(pixoo: Pixoo) -> None:
    """Draw animated LSC logo: blue square, white text, neon trail on edges."""
    s = _LOGO_SIZE

    # Filled blue square
    pixoo.draw_filled_rectangle_from_top_left_to_bottom_right_rgb(
        0, 0, s - 1, s - 1, *config.COLOR_BLUE
    )

    # "LSC" centered
    _text(pixoo, "LSC", _center_x("LSC", 0, s), 4, 255, 255, 255)

    # Neon trail running along perimeter (~8s per loop)
    perim = 4 * (s - 1)  # 48 steps
    pos = int(time.time() * 6) % perim
    for i in range(5):
        px, py = _perimeter_pos(pos - i, s)
        fade = max(0, 255 - i * 50)
        _pixel(pixoo, px, py, 0, fade, fade)  # cyan comet


# ── Screen 1: Today Clock-In ──

class ClockInScreen:
    def __init__(self, hr: HRStatsCollector):
        self._hr = hr
        self._frames: list[list[int]] | None = None

    def invalidate(self) -> None:
        self._frames = None

    def _build_frames(self, pixoo: Pixoo) -> list[list[int]]:
        pixoo.fill_rgb(0, 0, 0)
        now = datetime.now(_BKK)

        # Logo on the left
        _draw_logo(pixoo)

        # Date + Time
        date_str = f"{now.day:02d} {_MONTHS[now.month - 1]} {now.strftime('%y')}"
        _text(pixoo, date_str, _center_x(date_str, 15, 49), 1, *config.COLOR_WHITE)

        time_str = now.strftime("%I:%M %p")
        _text(pixoo, time_str, _center_x(time_str, 15, 49), 7, *config.COLOR_CYAN)

        _separator(pixoo, 13)

        hr = self._hr.get_today()

        if hr.error:
            _text(pixoo, "DB ERROR", 8, 35, *config.COLOR_RED)
        else:
            sw, sh = 31, 23
            _stat_square(pixoo, 0,  15, sw, sh, "ONTIME", hr.on_time, config.COLOR_GREEN)
            _stat_square(pixoo, 33, 15, sw, sh, "LATE",   hr.late,    config.COLOR_ORANGE)
            _stat_square(pixoo, 0,  40, sw, sh, "LEAVE",  hr.leave,   config.COLOR_YELLOW)
            _stat_square(pixoo, 33, 40, sw, sh, "ABSENT", hr.absent,  config.COLOR_RED)

        return [list(pixoo._Pixoo__buffer)]

    def render(self, pixoo: Pixoo, screen_index: int, total_screens: int) -> None:
        if self._frames is None:
            self._frames = self._build_frames(pixoo)
        pixoo._Pixoo__buffer = list(self._frames[0])
        pixoo.push()


# ── Screen 2: Logo ──

class LogoScreen:
    dwell = 5  # brief interlude between screens

    def __init__(self):
        self._frames: list[list[int]] | None = None

    def _build_frames(self, pixoo: Pixoo) -> list[list[int]]:
        """Pre-render two blink frames (text on / text off)."""
        frames = []
        for show_text in (True, False):
            pixoo.fill_rgb(*config.COLOR_BLUE)
            if show_text:
                text = "LOOK SOCIAL!"
                _text(pixoo, text, _center_x(text, 0, 64), 30, 255, 255, 255)
            frames.append(list(pixoo._Pixoo__buffer))
        return frames

    def invalidate(self) -> None:
        self._frames = None

    def render(self, pixoo: Pixoo, screen_index: int, total_screens: int) -> bool:
        """Send animation once. Returns True to signal self-looping."""
        if self._frames is None:
            self._frames = self._build_frames(pixoo)
        _send_animation(pixoo, self._frames, speed_ms=300)
        return True


# ── Screen 3: First-In Ranking ──

# 5×5 diamond star
_STAR_PIXELS = [
    (2, 0),
    (1, 1), (2, 1), (3, 1),
    (0, 2), (1, 2), (2, 2), (3, 2), (4, 2),
    (1, 3), (2, 3), (3, 3),
    (2, 4),
]

_RANK_COLORS = [
    (255, 215, 0),    # 1st: gold
    (192, 192, 192),  # 2nd: silver
    (205, 127, 50),   # 3rd: bronze
]


class RankingScreen:
    def __init__(self, hr: HRStatsCollector):
        self._hr = hr
        self._frames: list[list[int]] | None = None

    def invalidate(self) -> None:
        self._frames = None

    def _build_frames(self, pixoo: Pixoo) -> list[list[int]]:
        pixoo.fill_rgb(0, 0, 0)

        # Star centered at top
        star_x = (64 - 5) // 2
        for dx, dy in _STAR_PIXELS:
            _pixel(pixoo, star_x + dx, dy, 255, 215, 0)

        # "FIRST IN" title centered below star
        title = "FIRST IN"
        _text(pixoo, title, _center_x(title, 0, 64), 6, 255, 215, 0)

        _separator(pixoo, 12)

        hr = self._hr.get_today()

        if hr.error:
            _text(pixoo, "DB ERROR", 8, 30, *config.COLOR_RED)
        else:
            for i, entry in enumerate(hr.first_in[:5]):
                y = 14 + i * 10
                color = _RANK_COLORS[i] if i < len(_RANK_COLORS) else config.COLOR_WHITE
                _text(pixoo, str(i + 1), 0, y, *color)
                _text(pixoo, entry.name[:6], 8, y, 255, 255, 255)
                _text(pixoo, entry.time_str, 64 - len(entry.time_str) * 4, y, *config.COLOR_CYAN)

        return [list(pixoo._Pixoo__buffer)]

    def render(self, pixoo: Pixoo, screen_index: int, total_screens: int) -> None:
        if self._frames is None:
            self._frames = self._build_frames(pixoo)
        pixoo._Pixoo__buffer = list(self._frames[0])
        pixoo.push()


# ── Screen 4: Weekly Bar Chart ──

_DAY_LABELS = ["M", "T", "W", "T", "F"]


class WeeklyBarChartScreen:
    def __init__(self, hr: HRStatsCollector):
        self._hr = hr
        self._frames: list[list[int]] | None = None

    def invalidate(self) -> None:
        self._frames = None

    def _build_frames(self, pixoo: Pixoo) -> list[list[int]]:
        pixoo.fill_rgb(0, 0, 0)

        # Title
        title = "WEEKLY"
        _text(pixoo, title, _center_x(title, 0, 64), 1, *config.COLOR_CYAN)

        week = self._hr.get_weekly()

        if week.error:
            _text(pixoo, "DB ERROR", 8, 30, *config.COLOR_RED)
            return [list(pixoo._Pixoo__buffer)]

        # Date range label
        _text(pixoo, week.date_label,
              _center_x(week.date_label, 0, 64), 7, *config.COLOR_GRAY)

        _separator(pixoo, 12)

        # Bar chart
        bar_w = 8
        gap = 4
        bar_area_w = bar_w * 5 + gap * 4  # 56
        start_x = (64 - bar_area_w) // 2  # 4
        bar_bottom = 50
        bar_top = 14
        max_h = bar_bottom - bar_top  # 36

        total = week.total_employees or 1
        today_dow = datetime.now(_BKK).isoweekday()

        for i, day in enumerate(week.days):
            x = start_x + i * (bar_w + gap)

            # Background bar (dark)
            pixoo.draw_filled_rectangle_from_top_left_to_bottom_right_rgb(
                x, bar_top, x + bar_w - 1, bar_bottom, *config.COLOR_DARK_GRAY
            )

            # On-time (green, from bottom)
            on_h = int(day.on_time / total * max_h)
            if on_h > 0:
                pixoo.draw_filled_rectangle_from_top_left_to_bottom_right_rgb(
                    x, bar_bottom - on_h + 1, x + bar_w - 1, bar_bottom,
                    *config.COLOR_GREEN
                )

            # Late (orange, stacked on top)
            lt_h = int(day.late / total * max_h)
            if lt_h > 0:
                pixoo.draw_filled_rectangle_from_top_left_to_bottom_right_rgb(
                    x, bar_bottom - on_h - lt_h + 1,
                    x + bar_w - 1, bar_bottom - on_h,
                    *config.COLOR_ORANGE
                )

            # Day label (highlight today in cyan)
            label_color = config.COLOR_CYAN if (i + 1) == today_dow else config.COLOR_WHITE
            _text(pixoo, _DAY_LABELS[i], x + (bar_w - 4) // 2, 52, *label_color)

        # Summary
        on_str = f"ON:{week.week_on_time}"
        lt_str = f"LT:{week.week_late}"
        _text(pixoo, on_str, 2, 58, *config.COLOR_GREEN)
        _text(pixoo, lt_str, 64 - len(lt_str) * 4 - 2, 58, *config.COLOR_ORANGE)

        return [list(pixoo._Pixoo__buffer)]

    def render(self, pixoo: Pixoo, screen_index: int, total_screens: int) -> None:
        if self._frames is None:
            self._frames = self._build_frames(pixoo)
        pixoo._Pixoo__buffer = list(self._frames[0])
        pixoo.push()


# ── Screen 5: Attendance Rate (ring gauge) ──

def _attendance_color(percent: float) -> tuple[int, int, int]:
    """High attendance = green (inverted: good = green)."""
    if percent >= 90:
        return config.COLOR_GREEN
    if percent >= 75:
        return config.COLOR_YELLOW
    if percent >= 50:
        return config.COLOR_ORANGE
    return config.COLOR_RED


def _draw_ring(pixoo: Pixoo, cx: int, cy: int, r_outer: int, r_inner: int,
               percent: float, fg_color: tuple[int, int, int]) -> None:
    """Draw a ring progress indicator (arc from 12 o'clock, clockwise)."""
    r_out_sq = r_outer * r_outer
    r_in_sq = r_inner * r_inner
    threshold = 2 * math.pi * min(percent, 100) / 100

    for y in range(max(0, cy - r_outer), min(64, cy + r_outer + 1)):
        for x in range(max(0, cx - r_outer), min(64, cx + r_outer + 1)):
            dx = x - cx
            dy = y - cy
            dist_sq = dx * dx + dy * dy
            if r_in_sq <= dist_sq <= r_out_sq:
                angle = math.atan2(dx, -dy)  # 0 = 12 o'clock, clockwise
                if angle < 0:
                    angle += 2 * math.pi
                color = fg_color if angle <= threshold else config.COLOR_DARK_GRAY
                _pixel(pixoo, x, y, *color)


class AttendanceRateScreen:
    def __init__(self, hr: HRStatsCollector):
        self._hr = hr
        self._frames: list[list[int]] | None = None

    def invalidate(self) -> None:
        self._frames = None

    def _build_frames(self, pixoo: Pixoo) -> list[list[int]]:
        pixoo.fill_rgb(0, 0, 0)

        # Title
        title = "ATTENDANCE"
        _text(pixoo, title, _center_x(title, 0, 64), 1, *config.COLOR_CYAN)

        hr = self._hr.get_today()

        if hr.error:
            _text(pixoo, "DB ERROR", 8, 30, *config.COLOR_RED)
            return [list(pixoo._Pixoo__buffer)]

        total = hr.total_employees or 1
        clocked = hr.on_time + hr.late
        percent = clocked / total * 100
        color = _attendance_color(percent)

        # Ring gauge
        cx, cy = 31, 28
        _draw_ring(pixoo, cx, cy, r_outer=18, r_inner=12,
                   percent=percent, fg_color=color)

        # Percentage centered inside ring
        pct_str = f"{int(percent)}%"
        _text(pixoo, pct_str, _center_x(pct_str, cx - 12, 24), cy - 3,
              *config.COLOR_WHITE)

        _separator(pixoo, 49)

        # Count
        count_str = f"{clocked}/{total} IN"
        _text(pixoo, count_str, _center_x(count_str, 0, 64), 51,
              *config.COLOR_WHITE)

        # Breakdown
        on_str = f"OT:{hr.on_time}"
        lt_str = f"LT:{hr.late}"
        _text(pixoo, on_str, 2, 57, *config.COLOR_GREEN)
        _text(pixoo, lt_str, 64 - len(lt_str) * 4 - 2, 57, *config.COLOR_ORANGE)

        return [list(pixoo._Pixoo__buffer)]

    def render(self, pixoo: Pixoo, screen_index: int, total_screens: int) -> None:
        if self._frames is None:
            self._frames = self._build_frames(pixoo)
        pixoo._Pixoo__buffer = list(self._frames[0])
        pixoo.push()
