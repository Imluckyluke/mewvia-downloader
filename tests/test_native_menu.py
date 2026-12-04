import os
from pathlib import Path
import subprocess

import pytest


ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("mode", ["stopped", "normal", "rollback"])
def test_update_keeps_data_and_restores_failed_release(tmp_path, mode):
    home = tmp_path / "install"
    home.mkdir()
    for name in ("app", ".venv", "data"):
        (home / name).mkdir()
    (home / "requirements.txt").write_text("previous\n")
    (home / ".env").write_text("synthetic configuration\n")
    (home / "data" / "bot.sqlite3").write_bytes(b"sentinel")
    result = subprocess.run(
        ["bash", "-euc", r'''
            source deploy/manage-native.sh
            export LOG="$HOME_TEST/calls"
            python3.12() {
                mkdir -p "$3/bin"
                printf '#!/bin/sh\nexit 0\n' > "$3/bin/python"
                chmod +x "$3/bin/python"
            }
            sleep() { :; }
            systemctl() {
                echo "$*" >> "$LOG"
                case "$1" in
                    is-active) [[ $MODE != stopped ]] ;;
                    start)
                        if [[ $MODE == rollback && -L $HOME_TEST/.venv ]]; then return 1; fi
                        ;;
                esac
            }
            update_native "$HOME_TEST" bot.service mirror.service
        '''], cwd=ROOT, env=os.environ | {"HOME_TEST": str(home), "MODE": mode},
        capture_output=True, text=True, check=False,
    )
    assert result.returncode == (1 if mode == "rollback" else 0), result.stderr
    assert (home / "data" / "bot.sqlite3").read_bytes() == b"sentinel"
    assert (home / ".env").read_text() == "synthetic configuration\n"
    log = (home / "calls").read_text()
    if mode == "stopped":
        assert "start " not in log and "stop " not in log
    else:
        assert "start mirror.service bot.service\n" in log
    if mode == "rollback":
        assert not (home / ".venv").is_symlink()
        assert (home / "requirements.txt").read_text() == "previous\n"
    else:
        assert (home / ".venv").is_symlink()
        assert (home / ".venv" / "bin" / "python").is_file()
