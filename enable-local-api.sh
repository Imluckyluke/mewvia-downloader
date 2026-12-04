#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
[[ $EUID == 0 && -d /run/systemd/system ]] || { echo 'Run: sudo bash enable-local-api.sh'; exit 1; }
exec 9>/run/lock/mewvia-downloader-install.lock
flock -n 9 || { echo 'Another installer session is in progress.'; exit 1; }
home=/opt/mewvia-downloader
units=/etc/systemd/system
config=/etc/mewvia-downloader
[[ -f $home/.env && ! -L $home/.env && $(stat -c %u "$home/.env") == 0 &&
   -f $home/app/features/bot_api_settings.py ]] || { echo 'Install or update the native downloader first.'; exit 1; }
grep -Fxq "ExecStart=$home/.venv/bin/python -m app" "$units/mewvia-downloader.service" || exit 1
grep -Fq 'bot-api-activate' "$home/app/features/bot_api_settings.py" || { echo 'Update the downloader with option 2 first.'; exit 1; }
grep -Fxq 'TELEGRAM_API_URL=' "$home/.env" || { echo 'This script is only for an installer-managed cloud setup.'; exit 1; }
grep -Eq '^BOT_API_OWNER_ID=[1-9][0-9]*$' "$home/.env" || { echo 'Set BOT_API_OWNER_ID in the downloader configuration first.'; exit 1; }
if systemctl cat telegram-bot-api.service >/dev/null 2>&1 || [[ -e $config || -e /opt/mewvia-telegram-bot-api ]]; then
    echo 'A Bot API service or its files already exist; refusing to overwrite them.'
    exit 1
fi
apt-get update
source deploy/build-local-api.sh
build_local_api
install -d -m 0755 /usr/local/lib/mewvia /var/lib/mewvia-api-activation
install -d -m 0700 "$config"
install -m 0644 deploy/activate-local-api.py /usr/local/lib/mewvia/
install -m 0644 deploy/{telegram-bot-api.service,mewvia-activate-api.service,mewvia-activate-api.path} "$units/"
install -d -m 0755 "$units/mewvia-downloader.service.d"
printf 'ready\n' > /var/lib/mewvia-api-activation/status
chmod 0644 /var/lib/mewvia-api-activation/status
systemctl daemon-reload
systemctl enable --now mewvia-activate-api.path
echo 'Ready. Open /botapi as the owner and tap Activate local Bot API after saving the credentials.'
