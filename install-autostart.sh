#!/usr/bin/env bash
set -euo pipefail

if [ "$EUID" -eq 0 ]; then
    echo 'Запустите скрипт от пользователя рабочего стола, без sudo.' >&2
    exit 1
fi

flag=''
case "${1:-}" in
    '') ;;
    --require-code) flag=' --require-code' ;;
    *) echo 'Использование: bash install-autostart.sh [--require-code]' >&2; exit 1 ;;
esac
if [ "$#" -gt 1 ]; then
    echo 'Использование: bash install-autostart.sh [--require-code]' >&2
    exit 1
fi

source_dir=$(cd -- "$(dirname -- "$0")" && pwd)
destination="$HOME/.local/share/lan-upload"
unit_dir="$HOME/.config/systemd/user"
install -d -m 755 "$destination" "$destination/web" "$destination/vendor" "$unit_dir"
install -m 644 "$source_dir/server.py" "$source_dir/qr_display.py" "$destination/"
install -m 644 "$source_dir/web/index.html" "$source_dir/web/style.css" "$source_dir/web/app.js" "$destination/web/"
install -m 644 "$source_dir/vendor/qrcodegen.py" "$destination/vendor/"

cat > "$unit_dir/lan-upload.service" <<EOF
[Unit]
Description=LAN file upload to desktop

[Service]
Type=simple
ExecStart=/usr/bin/python3 "%h/.local/share/lan-upload/server.py"$flag
Restart=on-failure
RestartSec=5

[Install]
WantedBy=default.target
EOF

systemctl --user daemon-reload
systemctl --user enable lan-upload.service
systemctl --user restart lan-upload.service
sleep 1
if ! systemctl --user is-active --quiet lan-upload.service; then
    echo 'Служба не запущена. Если сервер уже запущен вручную, остановите его и повторите установку.' >&2
    journalctl --user -u lan-upload.service -n 10 --no-pager
    exit 1
fi
systemctl --user is-active lan-upload.service
journalctl --user -u lan-upload.service -n 10 --no-pager
