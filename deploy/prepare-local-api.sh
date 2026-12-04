#!/usr/bin/env bash

# The caller holds the installer lock. Never take over an unrelated API service.
prepare_local_api() {
    local units=/etc/systemd/system config=/etc/mewvia-downloader
    local state=/var/lib/mewvia-api-activation lib=/usr/local/lib/mewvia
    if systemctl cat telegram-bot-api.service >/dev/null 2>&1 ||
        systemctl cat mewvia-activate-api.service >/dev/null 2>&1 ||
        systemctl cat mewvia-activate-api.path >/dev/null 2>&1 ||
        [[ -e $config || -e /opt/mewvia-telegram-bot-api || -e $state || -e $lib ]]; then
        if [[ -L $state || -L $state/status || -L $config || -L $lib ||
            $(stat -c '%u:%a' "$config" 2>/dev/null) != 0:700 ||
            $(stat -c '%u:%a' "$lib" 2>/dev/null) != 0:755 ||
            $(stat -c '%u:%a' "$state" 2>/dev/null) != 0:755 ||
            $(stat -c '%u:%a' "$state/status" 2>/dev/null) != 0:644 ||
            ! -x /opt/mewvia-telegram-bot-api/bin/telegram-bot-api ]] ||
            ! grep -Exq 'ready|working|failed' "$state/status" ||
            ! cmp -s -- deploy/telegram-bot-api.service "$units/telegram-bot-api.service" ||
            ! cmp -s -- deploy/mewvia-activate-api.service "$units/mewvia-activate-api.service" ||
            ! cmp -s -- deploy/mewvia-activate-api.path "$units/mewvia-activate-api.path"; then
            echo 'An existing Bot API or its files were found. Refusing to overwrite an unmanaged installation.' >&2
            return 1
        fi
        install -m 0644 deploy/activate-local-api.py "$lib/" || return 1
        return 0
    fi
    command -v apt-get >/dev/null || { echo 'An APT-based Linux host is required.' >&2; return 1; }
    apt-get update
    source deploy/build-local-api.sh
    build_local_api
    install -d -m 0755 "$lib" "$state" "$units/mewvia-downloader.service.d"
    install -d -m 0700 "$config"
    install -m 0644 deploy/activate-local-api.py "$lib/"
    install -m 0644 deploy/{telegram-bot-api.service,mewvia-activate-api.service,mewvia-activate-api.path} "$units/"
    printf 'ready\n' > "$state/status"
    chmod 0644 "$state/status"
    systemctl daemon-reload
}

activate_local_api_ssh() {
    /usr/bin/python3 -I /usr/local/lib/mewvia/activate-local-api.py --ssh
}

install_and_activate_local_api() (
    set +x
    local home=$1 answer api_id api_hash
    if [[ ! -f $home/.env || -L $home/.env || $(stat -c %u "$home/.env") != 0 ]] ||
        ! grep -Fxq 'TELEGRAM_API_URL=' "$home/.env"; then
        echo 'Option 10 is for cloud installations. Use option 7 to change credentials on an installer-managed local Bot API.' >&2
        return 1
    fi
    printf '\n%s\n' '  INSTALL AND ACTIVATE LOCAL BOT API' \
        '  The build can take a while. The bot will go offline briefly during migration.'
    ask answer 'Have active transfers finished, and is the bot ready to migrate? yes/no [no]' no '^(yes|no)$'
    if [[ $answer != yes ]]; then echo 'Cancelled. No changes made.'; return 0; fi
    ask_api_credentials api_id api_hash
    prepare_local_api
    # Keep both values out of argv, environment, the terminal, and the Telegram staging directory.
    printf '%s\n%s\n' "$api_id" "$api_hash" | activate_local_api_ssh
    echo 'Local Bot API activated. Open /botapi in Telegram to check the new mode.'
)
