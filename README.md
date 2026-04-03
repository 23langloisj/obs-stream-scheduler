# OBS Stream Scheduler

Automatically starts and stops OBS streaming on a daily schedule. Built for unattended golf course live streams running on a Dell micro PC.

## Prerequisites

- **Python 3.9+** — [python.org/downloads](https://www.python.org/downloads/)
- **OBS Studio 28+** with WebSocket server enabled
- Windows (for Task Scheduler integration)

## Quick Setup

1. **Enable OBS WebSocket:**
   - Open OBS → Tools → WebSocket Server Settings
   - Check "Enable WebSocket server"
   - Set a password and note the port (default: 4455)

2. **Edit `config.yaml`:**
   - Set `password` to match your OBS WebSocket password
   - Adjust start/stop times as needed
   - Mark days off (e.g., `saturday: "off"`)

3. **Run the installer:**
   ```
   install.bat
   ```
   This creates a Python virtual environment, installs dependencies, and registers a Windows Task Scheduler job to run at startup.

4. **Test it:**
   ```
   venv\Scripts\python.exe stream_scheduler.py
   ```
   You should see "Connected to OBS WebSocket" in the console output.

## Configuration

All settings live in `config.yaml`. Times use 24-hour format.

### Schedule

```yaml
schedule:
  default:
    start: "06:30"
    stop: "18:00"
  overrides:
    saturday: "off"
    sunday: "off"
    # wednesday:
    #   start: "07:00"
    #   stop: "16:00"
```

- **default** applies to every day unless overridden
- **overrides** can set `"off"` (no stream) or custom start/stop times per day
- Day names are lowercase: monday, tuesday, wednesday, thursday, friday, saturday, sunday

### OBS Connection

```yaml
obs:
  host: "localhost"
  port: 4455
  password: "your_password_here"
```

## How It Works

1. On startup, the script waits for OBS to be reachable (retries every 10 seconds)
2. If the current time is inside today's schedule window, streaming starts immediately (reboot recovery)
3. Scheduled jobs start and stop the stream at the configured times
4. A health check runs every 5 minutes — if the stream should be active but isn't (e.g., OBS crashed and restarted), it restarts the stream
5. At midnight, the schedule rebuilds to pick up the next day's overrides

## Logs

Logs are written to `stream_scheduler.log` in the project directory. The log file rotates at 5 MB with 3 backups, so it won't fill your disk.

## Troubleshooting

| Problem | Solution |
|---|---|
| "OBS connection failed" in logs | Make sure OBS is running and WebSocket is enabled (Tools → WebSocket Server Settings) |
| Wrong password errors | Update `password` in `config.yaml` to match OBS WebSocket settings |
| Stream doesn't start at scheduled time | Check that today isn't set to `"off"` in overrides. Verify times are in 24-hour format |
| Script doesn't run after reboot | Open Task Scheduler and verify "OBS Stream Scheduler" task exists and is enabled |
| Task Scheduler job failed to create | Re-run `install.bat` as Administrator |

## Running Manually

If you prefer not to use Task Scheduler:

```
venv\Scripts\python.exe stream_scheduler.py
```

To run without a console window:

```
venv\Scripts\pythonw.exe stream_scheduler.py
```

## Stopping the Scheduler

- **If running in a console:** Press Ctrl+C
- **If running via Task Scheduler:** Open Task Scheduler → find "OBS Stream Scheduler" → End task
- **To unregister the scheduled task:**
  ```
  schtasks /delete /tn "OBS Stream Scheduler" /f
  ```
