#!/usr/bin/env bash
# Shared interactive configuration for the native and Docker installers.

ask() {
    local variable=$1 label=$2 default=$3 pattern=$4 value
    while true; do
        read -r -p "$label: " value || exit 1
        value=${value:-$default}
        if [[ $value =~ $pattern ]]; then
            printf -v "$variable" '%s' "$value"
            return
        fi
        echo 'Invalid value; try again.' >&2
    done
}

secret() {
    local variable=$1 label=$2 pattern=$3 value
    while true; do
        read -rs -p "$label: " value || exit 1
        echo >&2
        if [[ $value =~ $pattern ]]; then
            printf -v "$variable" '%s' "$value"
            return
        fi
        echo 'Invalid value; try again.' >&2
    done
}

configure() {
    local mode=$1
    secret BOT_TOKEN 'BotFather bot token (hidden)' '^[0-9]+:[A-Za-z0-9_-]{20,}$'
    ask BOT_API_OWNER_ID 'Owner Telegram numeric ID (blank disables owner panel)' '' '^([1-9][0-9]{0,15})?$'
    ask ADMIN_IDS 'Admin IDs, comma-separated (blank = owner if set)' "$BOT_API_OWNER_ID" '^([1-9][0-9]*(,[1-9][0-9]*)*)?$'
    ask ALLOWED_USER_IDS 'Allowed user IDs, comma-separated (blank = everyone)' '' '^([1-9][0-9]*(,[1-9][0-9]*)*)?$'
    ask ALLOW_GROUPS 'Enable groups? true/false [false]' false '^(true|false)$'
    ask DAILY_QUOTA 'Daily quota per user [0 = unlimited]' 0 '^[0-9]{1,6}$'
    ask LEECH_BLOCKED_IPS 'Host public IPs to block in direct downloads, comma-separated (optional)' '' '^[0-9A-Fa-f:.,]*$'
    local choices='cloud|existing' default_mode=cloud
    if [[ $mode == native ]]; then
        choices='cloud|existing|install'
        if [[ -n ${LOCAL_API_CREDENTIALS:-} ]]; then default_mode=install; fi
        if [[ -n ${EXISTING_LOCAL_API_URL:-} ]]; then default_mode=existing; fi
    fi
    ask API_MODE "Bot API mode ($choices) [$default_mode]" "$default_mode" "^($choices)$"
    TELEGRAM_API_URL=
    if [[ $API_MODE == existing ]]; then
        ask TELEGRAM_API_URL "Private Bot API base URL (no token, path or query) [${EXISTING_LOCAL_API_URL:-}]" "${EXISTING_LOCAL_API_URL:-}" '^https?://(\[[0-9A-Fa-f:]+\]|[A-Za-z0-9.-]+)(:[0-9]{1,5})?/?$'
    elif [[ $API_MODE == install ]]; then
        TELEGRAM_API_URL=http://127.0.0.2:8081
        local credential_mode credential_path default_credentials=manual
        if [[ -n ${LOCAL_API_CREDENTIALS:-} ]]; then default_credentials=file; fi
        ask credential_mode "API credentials (file|manual) [$default_credentials]" "$default_credentials" '^(file|manual)$'
        if [[ $credential_mode == file ]]; then
            ask credential_path "Root-only credentials file [${LOCAL_API_CREDENTIALS:-}]" "${LOCAL_API_CREDENTIALS:-}" '^/.+$'
            load_local_api_credentials "$credential_path"
        else
            ask TELEGRAM_API_ID 'Telegram API ID from my.telegram.org' '' '^[1-9][0-9]{0,9}$'
            secret TELEGRAM_API_HASH 'Telegram API hash (hidden)' '^[0-9A-Fa-f]{32}$'
        fi
    fi
    if [[ $API_MODE != cloud ]]; then
        echo 'If migrating an existing token, stop its old poller and log out from the cloud Bot API first.'
        local confirmed
        ask confirmed 'Ready to use this token with the local API? yes/no [no]' no '^(yes|no)$'
        [[ $confirmed == yes ]] || exit 1
    fi
}

load_local_api_credentials() {
    local path=$1 key content
    [[ -f $path && ! -L $path && $(stat -c '%u:%a' -- "$path") =~ ^0:(400|600)$ ]] || {
        echo 'API credentials must be a root-owned file with mode 0400 or 0600.' >&2
        return 1
    }
    TELEGRAM_API_ID= TELEGRAM_API_HASH=
    while IFS='=' read -r key content || [[ -n $key ]]; do
        case $key in
            TELEGRAM_API_ID) TELEGRAM_API_ID=$content ;;
            TELEGRAM_API_HASH) TELEGRAM_API_HASH=$content ;;
        esac
    done < "$path"
    [[ $TELEGRAM_API_ID =~ ^[1-9][0-9]{0,9}$ && $TELEGRAM_API_HASH =~ ^[0-9A-Fa-f]{32}$ ]] || {
        echo 'The existing API credentials file has an invalid format.' >&2
        return 1
    }
}

configure_mirror() {
    ask MIRROR_ENABLED 'Enable private-chat file mirror? yes/no [no]' no '^(yes|no)$'
    if [[ $MIRROR_ENABLED == yes ]]; then
        ask FILE_LINK_BASE_URL 'Public download base URL (HTTPS proxy or direct HTTP URL, no path)' '' '^https?://(\[[0-9A-Fa-f:]+\]|[A-Za-z0-9.-]+)(:[0-9]{1,5})?/?$'
        ask MIRROR_BIND 'Mirror listener: 127.0.0.1 (local proxy) or 0.0.0.0 (public HTTP) [127.0.0.1]' 127.0.0.1 '^(127\.0\.0\.1|0\.0\.0\.0)$'
        if [[ $MIRROR_BIND == 0.0.0.0 ]]; then
            echo 'Port 2526 will listen on all IPv4 interfaces. Direct HTTP links are not encrypted.' >&2
            local confirmed
            ask confirmed 'Proceed with a public listener? yes/no [no]' no '^(yes|no)$'
            [[ $confirmed == yes ]] || exit 1
        fi
    fi
}

write_bot_env() {
    printf '%s\n' "BOT_TOKEN=$BOT_TOKEN" "ADMIN_IDS=$ADMIN_IDS" "ALLOWED_USER_IDS=$ALLOWED_USER_IDS" \
        "ALLOW_GROUPS=$ALLOW_GROUPS" "DAILY_QUOTA=$DAILY_QUOTA" "LEECH_BLOCKED_IPS=$LEECH_BLOCKED_IPS" \
        "TELEGRAM_API_URL=$TELEGRAM_API_URL"
    if [[ -n $BOT_API_OWNER_ID ]]; then printf 'BOT_API_OWNER_ID=%s\n' "$BOT_API_OWNER_ID"; fi
    if [[ ${MIRROR_ENABLED:-no} == yes ]]; then printf 'FILE_LINK_BASE_URL=%s\n' "$FILE_LINK_BASE_URL"; fi
}
