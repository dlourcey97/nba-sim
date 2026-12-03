"""Install the 15-minute injury monitor for 11:00 AM through 10:00 PM Central."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LABEL = "com.nba-sim.news-monitor"
PLIST = Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"

BODY = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>{LABEL}</string>
  <key>ProgramArguments</key>
  <array>
    <string>{ROOT}/.venv/bin/python</string>
    <string>{ROOT}/scripts/news_monitor.py</string>
  </array>
  <key>WorkingDirectory</key>
  <string>{ROOT}</string>
  <key>EnvironmentVariables</key>
  <dict>
    <key>DATA_DIR</key>
    <string>/Users/deanlourcey/nba_data</string>
    <key>PYTHONPATH</key>
    <string>{ROOT}</string>
  </dict>
  <key>StartCalendarInterval</key>
  <array>
"""
for hour in range(11, 23):
    for minute in (0, 15, 30, 45):
        BODY += (
            "    <dict>\n"
            f"      <key>Hour</key><integer>{hour}</integer>\n"
            f"      <key>Minute</key><integer>{minute}</integer>\n"
            "    </dict>\n"
        )
BODY += f"""  </array>
  <key>StandardOutPath</key>
  <string>/tmp/nba-news-monitor.log</string>
  <key>StandardErrorPath</key>
  <string>/tmp/nba-news-monitor.log</string>
</dict>
</plist>
"""


def main() -> None:
    PLIST.parent.mkdir(parents=True, exist_ok=True)
    PLIST.write_text(BODY, encoding="utf-8")
    uid = os.getuid()
    subprocess.run(["launchctl", "bootout", f"gui/{uid}/{LABEL}"], check=False)
    subprocess.run(["launchctl", "bootstrap", f"gui/{uid}", str(PLIST)], check=True)
    print(f"installed {PLIST}")


if __name__ == "__main__":
    main()
