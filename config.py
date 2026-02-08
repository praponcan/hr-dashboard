"""Configuration for the Pixoo64 HR dashboard."""

import os

# Device
DEFAULT_IP = os.environ.get("PIXOO_IP", "192.168.1.100")
SCREEN_SIZE = 64
SCREEN_DWELL_TIME = 10  # seconds per screen

# Database
DB_URL = os.environ["DATABASE_URL"]
HR_CACHE_TTL = 300  # seconds between DB refreshes
DATA_REFRESH_INTERVAL = 300  # seconds between full screen rebuilds

# Colors
COLOR_CYAN = (0, 255, 255)
COLOR_GRAY = (180, 180, 180)
COLOR_DARK_GRAY = (30, 30, 30)
COLOR_GREEN = (0, 255, 0)
COLOR_YELLOW = (255, 255, 0)
COLOR_ORANGE = (255, 165, 0)
COLOR_RED = (255, 0, 0)
COLOR_WHITE = (255, 255, 255)
COLOR_BLUE = (0, 0, 255)

# Usage thresholds → color (high = bad for attendance inversion)
USAGE_THRESHOLDS = [
    (90, COLOR_RED),
    (80, COLOR_ORANGE),
    (60, COLOR_YELLOW),
    (0, COLOR_GREEN),
]


def usage_color(percent: float) -> tuple[int, int, int]:
    """Return the color for a given usage percentage."""
    for threshold, color in USAGE_THRESHOLDS:
        if percent >= threshold:
            return color
    return COLOR_GREEN
