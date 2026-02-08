"""Entry point for the Pixoo64 HR Dashboard."""

import argparse
import signal
import sys
import time

from pixoo import Pixoo, SimulatorConfiguration

import config
from hr_stats import HRStatsCollector
from screens import ClockInScreen, RankingScreen, WeeklyBarChartScreen, AttendanceRateScreen


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Pixoo64 HR Dashboard")
    parser.add_argument("--ip", default=config.DEFAULT_IP, help="Pixoo device IP address")
    parser.add_argument("--brightness", type=int, default=None, help="Display brightness 0-100")
    parser.add_argument(
        "--simulated", action="store_true", help="Run with tkinter simulator instead of real device"
    )
    parser.add_argument(
        "--dwell",
        type=float,
        default=config.SCREEN_DWELL_TIME,
        help="Seconds per screen before rotating",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    dwell = max(1.0, args.dwell)

    # Init display
    if args.simulated:
        pixoo = Pixoo(
            args.ip,
            size=config.SCREEN_SIZE,
            simulated=True,
            simulation_config=SimulatorConfiguration(scale=8),
        )
    else:
        pixoo = Pixoo(args.ip, size=config.SCREEN_SIZE)

    if args.brightness is not None:
        pixoo.set_brightness(max(0, min(100, args.brightness)))

    hr = HRStatsCollector()
    screens = [ClockInScreen(hr), RankingScreen(hr), WeeklyBarChartScreen(hr), AttendanceRateScreen(hr)]
    current = 0
    last_refresh = 0.0

    # Graceful shutdown
    running = True

    def shutdown(signum, frame):
        nonlocal running
        running = False

    signal.signal(signal.SIGINT, shutdown)
    signal.signal(signal.SIGTERM, shutdown)

    print(f"HR Dashboard running ({'simulated' if args.simulated else args.ip}), dwell={dwell}s")
    print("Press Ctrl+C to stop.")

    while running:
        # Refresh data every DATA_REFRESH_INTERVAL → invalidate frame caches
        now = time.monotonic()
        if now - last_refresh >= config.DATA_REFRESH_INTERVAL:
            for s in screens:
                s.invalidate()
            last_refresh = now

        try:
            screen_dwell = getattr(screens[current], 'dwell', dwell)
            screens[current].render(pixoo, current, len(screens))
        except Exception as e:
            print(f"Error: {e}", file=sys.stderr)

        # Wait for dwell time, then rotate
        dwell_end = time.monotonic() + screen_dwell
        while running and time.monotonic() < dwell_end:
            time.sleep(0.1)

        current = (current + 1) % len(screens)

    # Clear screen on exit
    print("Shutting down...")
    try:
        pixoo.fill_rgb(0, 0, 0)
        pixoo.push()
    except Exception:
        pass


if __name__ == "__main__":
    main()
