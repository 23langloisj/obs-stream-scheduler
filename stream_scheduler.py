"""
OBS Stream Scheduler
Automatically starts and stops OBS streaming on a daily schedule.
Designed to run unattended via Windows Task Scheduler.
"""

import sys
import time
import logging
from datetime import datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path

import yaml
import schedule
import obsws_python as obs

CONFIG_PATH = Path(__file__).parent / "config.yaml"
HEALTH_CHECK_INTERVAL_MIN = 5
OBS_RETRY_INTERVAL_SEC = 10

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

def load_config():
    with open(CONFIG_PATH, "r") as f:
        return yaml.safe_load(f)

def get_day_schedule(config):
    """Return (start, stop) times for today, or None if the day is off."""
    day_name = datetime.now().strftime("%A").lower()
    sched = config["schedule"]
    override = sched.get("overrides", {}).get(day_name)

    if override == "off":
        return None

    if isinstance(override, dict):
        return override["start"], override["stop"]

    default = sched["default"]
    return default["start"], default["stop"]

def parse_time(t):
    """Parse 'HH:MM' string into hour and minute ints."""
    parts = t.strip().split(":")
    return int(parts[0]), int(parts[1])

def is_in_schedule_window(config):
    """Check whether the current time falls inside today's schedule window."""
    day_sched = get_day_schedule(config)
    if day_sched is None:
        return False
    start_str, stop_str = day_sched
    sh, sm = parse_time(start_str)
    eh, em = parse_time(stop_str)
    now = datetime.now()
    start_min = sh * 60 + sm
    end_min = eh * 60 + em
    now_min = now.hour * 60 + now.minute
    return start_min <= now_min < end_min

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

def setup_logging(config):
    log_cfg = config.get("logging", {})
    log_file = Path(__file__).parent / log_cfg.get("file", "stream_scheduler.log")
    max_bytes = log_cfg.get("max_bytes", 5 * 1024 * 1024)
    backup_count = log_cfg.get("backup_count", 3)

    logger = logging.getLogger("obs_scheduler")
    logger.setLevel(logging.INFO)

    handler = RotatingFileHandler(log_file, maxBytes=max_bytes, backupCount=backup_count)
    handler.setFormatter(logging.Formatter("%(asctime)s  %(levelname)-8s  %(message)s"))
    logger.addHandler(handler)

    console = logging.StreamHandler(sys.stdout)
    console.setFormatter(logging.Formatter("%(asctime)s  %(levelname)-8s  %(message)s"))
    logger.addHandler(console)

    return logger

# ---------------------------------------------------------------------------
# OBS Connection
# ---------------------------------------------------------------------------

class OBSConnection:
    def __init__(self, config, logger):
        self.host = config["obs"]["host"]
        self.port = config["obs"]["port"]
        self.password = config["obs"]["password"]
        self.logger = logger
        self.client = None

    def connect(self):
        """Attempt a single connection to OBS WebSocket. Returns True on success."""
        try:
            self.client = obs.ReqClient(
                host=self.host, port=self.port, password=self.password
            )
            self.logger.info("Connected to OBS WebSocket at %s:%s", self.host, self.port)
            return True
        except Exception as e:
            self.client = None
            self.logger.warning("OBS connection failed: %s", e)
            return False

    def ensure_connected(self):
        """Return True if connected (reconnecting if necessary)."""
        if self.client is not None:
            try:
                self.client.get_version()
                return True
            except Exception:
                self.logger.warning("Lost OBS connection, will reconnect")
                self.client = None
        return self.connect()

    def is_streaming(self):
        """Return True if OBS is currently streaming."""
        try:
            status = self.client.get_stream_status()
            return status.output_active
        except Exception as e:
            self.logger.warning("Could not get stream status: %s", e)
            return False

    def start_stream(self):
        """Idempotent: start streaming only if not already active."""
        if not self.ensure_connected():
            self.logger.error("Cannot start stream - not connected to OBS")
            return
        if self.is_streaming():
            self.logger.info("Stream already active, nothing to do")
            return
        try:
            self.client.start_stream()
            self.logger.info("Stream STARTED")
        except Exception as e:
            self.logger.error("Failed to start stream: %s", e)

    def stop_stream(self):
        """Idempotent: stop streaming only if currently active."""
        if not self.ensure_connected():
            self.logger.error("Cannot stop stream - not connected to OBS")
            return
        if not self.is_streaming():
            self.logger.info("Stream already stopped, nothing to do")
            return
        try:
            self.client.stop_stream()
            self.logger.info("Stream STOPPED")
        except Exception as e:
            self.logger.error("Failed to stop stream: %s", e)

# ---------------------------------------------------------------------------
# Scheduling
# ---------------------------------------------------------------------------

def build_daily_schedule(obs_conn, config, logger):
    """Clear and rebuild today's schedule jobs. Called once per day at midnight."""
    schedule.clear()
    day_sched = get_day_schedule(config)

    if day_sched is None:
        day_name = datetime.now().strftime("%A")
        logger.info("Today (%s) is set to OFF - no stream scheduled", day_name)
        return

    start_str, stop_str = day_sched
    logger.info("Today's schedule: start %s, stop %s", start_str, stop_str)

    schedule.every().day.at(start_str).do(obs_conn.start_stream)
    schedule.every().day.at(stop_str).do(obs_conn.stop_stream)

    # Rebuild schedule at midnight for next day's overrides
    schedule.every().day.at("00:00").do(build_daily_schedule, obs_conn, config, logger)

    # Health check every 5 minutes
    schedule.every(HEALTH_CHECK_INTERVAL_MIN).minutes.do(health_check, obs_conn, config, logger)

def health_check(obs_conn, config, logger):
    """If we're inside the schedule window but the stream isn't running, restart it."""
    if not is_in_schedule_window(config):
        return
    if not obs_conn.ensure_connected():
        logger.warning("Health check: OBS not reachable, will retry next cycle")
        return
    if not obs_conn.is_streaming():
        logger.warning("Health check: stream should be active but isn't - restarting")
        obs_conn.start_stream()

# ---------------------------------------------------------------------------
# Startup
# ---------------------------------------------------------------------------

def wait_for_obs(obs_conn, logger):
    """Block until OBS WebSocket is reachable (handles boot-order race)."""
    logger.info("Waiting for OBS WebSocket...")
    while True:
        if obs_conn.connect():
            return
        time.sleep(OBS_RETRY_INTERVAL_SEC)

def reboot_recovery(obs_conn, config, logger):
    """If the script starts inside a schedule window, begin streaming immediately."""
    if is_in_schedule_window(config):
        logger.info("Reboot recovery: inside schedule window, starting stream")
        obs_conn.start_stream()
    else:
        logger.info("Outside schedule window, stream will start at next scheduled time")

# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    config = load_config()
    logger = setup_logging(config)
    logger.info("=" * 50)
    logger.info("OBS Stream Scheduler starting")

    obs_conn = OBSConnection(config, logger)

    wait_for_obs(obs_conn, logger)
    reboot_recovery(obs_conn, config, logger)
    build_daily_schedule(obs_conn, config, logger)

    logger.info("Entering main loop (Ctrl+C to quit)")
    try:
        while True:
            schedule.run_pending()
            time.sleep(1)
    except KeyboardInterrupt:
        logger.info("Shutting down")

if __name__ == "__main__":
    main()
