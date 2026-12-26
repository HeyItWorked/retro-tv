#!/bin/bash
# Start TV Hub (if needed), then open the phone remote in the default browser.
# "start.sh tv" opens the old TV in its own app window instead.
# "start.sh hub" opens nothing: login uses it so the phone remote is ready.
cd "$(dirname "$0")"
URL="http://127.0.0.1:8765/"
for b in brave-browser brave google-chrome google-chrome-stable chromium chromium-browser; do command -v "$b" >/dev/null && { BROWSER=$b; break; }; done

if ! curl -sf -o /dev/null "$URL"; then
  systemd-run --user --collect --unit tvhub -p Restart=on-failure --working-directory="$(pwd)" python3 "$(pwd)/server.py" >/dev/null 2>&1 \
    || setsid -f python3 "$(pwd)/server.py" >/dev/null 2>&1

  UP=0
  for _ in $(seq 1 20); do curl -sf -o /dev/null "$URL" && { UP=1; break; }; sleep 0.25; done
  if [ "$UP" != 1 ]; then
    echo "TV Hub failed to start. Check: journalctl --user -u tvhub* --no-pager | tail -20"
    exit 1
  fi
fi

[ "$1" = hub ] && exit

if [ "$1" = tv ]; then
  wmctrl -F -a "Old TV" 2>/dev/null && exit  # already open: bring it forward
  # systemd owns the browser, so closing the terminal (or whatever ran this) cannot take it down
  exec systemd-run --user --collect --quiet "${BROWSER:-brave-browser}" --app="http://localhost:8765/tv"
fi
xdg-open "$URL" >/dev/null 2>&1 &
