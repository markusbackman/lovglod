#!/bin/bash
# Installerar vakten på riggdatorn för den inloggade användaren (automatisk
# inloggning krävs, se docs/TESTA.md, "Riggdatorn").
#
# macOS: två LaunchAgents
#   se.lovglod.vakt   kör vakt.py var femtonde minut
#   se.lovglod.vaken  håller datorn vaken (caffeinate), utan sudo
# Linux: en systemd --user-timer, lovglod-vakt.timer
#
#   ./installera-vakt.sh [python]     python = den som har pyserial, numpy, pytest
#   ./installera-vakt.sh --av         tar bort dem
set -euo pipefail
RIGG="$(cd "$(dirname "$0")" && pwd)"
PY="${1:-$RIGG/.venv/bin/python}"
[ "${1:-}" = "--av" ] && PY=""
mkdir -p "$RIGG/resultat"
RPATH="$HOME/.local/bin:$HOME/.local/share/mise/shims:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"

if [ "$(uname)" = "Linux" ]; then
  # systemd --user: vakt.timer var femtonde minut. Användaren ska vara
  # automatiskt inloggad (då når tjänsten nyckelringen där gh har sin token)
  # och höra till gruppen som äger serieporten (uucp på Arch, dialout på Debian).
  UD="$HOME/.config/systemd/user"
  systemctl --user disable --now lovglod-vakt.timer 2>/dev/null || true
  rm -f "$UD/lovglod-vakt.service" "$UD/lovglod-vakt.timer"
  if [ -z "$PY" ]; then systemctl --user daemon-reload; echo "Vakten avinstallerad."; exit 0; fi
  [ -x "$PY" ] || { echo "Hittar ingen python på $PY"; exit 1; }
  mkdir -p "$UD"
  cat > "$UD/lovglod-vakt.service" <<UNIT
[Unit]
Description=LövGlöd testrigg: prova nya pre-releaser
After=network-online.target

[Service]
Type=oneshot
WorkingDirectory=$RIGG
Environment=PATH=$RPATH
Environment=LANG=C.UTF-8
# systemd-inhibit: datorn somnar inte mitt i en körning.
ExecStart=/usr/bin/systemd-inhibit --what=sleep:idle --who=lovglod-vakt --why="testriggen kör" $PY $RIGG/vakt.py
StandardOutput=append:$RIGG/resultat/vakt.stdout.log
StandardError=append:$RIGG/resultat/vakt.stdout.log
UNIT
  cat > "$UD/lovglod-vakt.timer" <<UNIT
[Unit]
Description=LövGlöd testrigg var femtonde minut

[Timer]
OnBootSec=2min
OnUnitInactiveSec=15min

[Install]
WantedBy=timers.target
UNIT
  systemctl --user daemon-reload
  systemctl --user enable --now lovglod-vakt.timer
  echo "Vakten installerad: var 15:e minut, logg i $RIGG/resultat/vakt.log"
  echo "Datorn får inte somna: stäng av viloläget i skrivbordet om det har ett."
  exit 0
fi

LA="$HOME/Library/LaunchAgents"
mkdir -p "$LA"

# gui/<uid>: agenterna hamnar i skrivbordssessionen även när skriptet körs
# över SSH — där når de nyckelringen (gh) och kameran.
DOM="gui/$(id -u)"
for n in vakt vaken; do
  launchctl bootout "$DOM/se.lovglod.$n" 2>/dev/null || true
  rm -f "$LA/se.lovglod.$n.plist"
done
[ -z "$PY" ] && { echo "Vakten avinstallerad."; exit 0; }
[ -x "$PY" ] || { echo "Hittar ingen python på $PY"; exit 1; }

cat > "$LA/se.lovglod.vakt.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>se.lovglod.vakt</string>
  <key>ProgramArguments</key><array>
    <string>$PY</string><string>$RIGG/vakt.py</string>
  </array>
  <key>WorkingDirectory</key><string>$RIGG</string>
  <key>EnvironmentVariables</key><dict>
    <key>PATH</key><string>$RPATH</string>
    <key>LANG</key><string>sv_SE.UTF-8</string>
  </dict>
  <key>StartInterval</key><integer>900</integer>
  <key>RunAtLoad</key><true/>
  <key>StandardOutPath</key><string>$RIGG/resultat/vakt.stdout.log</string>
  <key>StandardErrorPath</key><string>$RIGG/resultat/vakt.stdout.log</string>
</dict></plist>
PLIST

cat > "$LA/se.lovglod.vaken.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>se.lovglod.vaken</string>
  <key>ProgramArguments</key><array>
    <string>/usr/bin/caffeinate</string><string>-i</string><string>-s</string>
  </array>
  <key>KeepAlive</key><true/>
  <key>RunAtLoad</key><true/>
</dict></plist>
PLIST

launchctl bootstrap "$DOM" "$LA/se.lovglod.vaken.plist"
launchctl bootstrap "$DOM" "$LA/se.lovglod.vakt.plist"
echo "Vakten installerad: var 15:e minut, logg i $RIGG/resultat/vakt.log"
