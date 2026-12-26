#!/usr/bin/env bash
# Read-only. Recognizes the documented local build, never executes backup code.
set -eu
export LC_ALL=C
unit=uuremote-native.service
bin="$HOME/.local/bin/uuremote-server"
button="$HOME/.local/bin/uu-screen-switch"
launcher="$HOME/.local/share/applications/uu-screen-switch.desktop"
if ! systemctl --user is-active --quiet "$unit"; then
    echo 'host=inactive-or-unavailable'
    exit 2
fi
pid=$(systemctl --user show "$unit" -p MainPID --value)
if [[ ! $pid =~ ^[1-9][0-9]*$ || ! -r /proc/$pid/environ ]] ||
   ! cmp -s "/proc/$pid/exe" "$bin"; then
    echo 'host=unknown-or-running-binary-mismatch'
    exit 3
fi
matches=0
for dir in "$HOME"/.local/state/uuremote/host-backups/display-*; do
    [[ -f $dir/accepted && -f $dir/candidate && -f $dir/candidate.sha256 ]] || continue
    read -r expected filename < "$dir/candidate.sha256" || continue
    [[ $filename = candidate && $expected =~ ^[a-f0-9]{64}$ ]] || continue
    cmp -s "$dir/candidate" "$bin" || continue
    hash=$(sha256sum < "$dir/candidate")
    [[ ${hash%% *} = "$expected" ]] || continue
    matches=$((matches+1))
    backup=$dir
done
if (( matches != 1 )); then
    echo "host=unconfirmed matching_backups=$matches"
    exit 4
fi
echo 'host=matches-accepted-build'
issues=0
report() {
    local label=$1
    shift
    if "$@"; then echo "$label=ok"; else echo "$label=check"; issues=1; fi
}
report button cmp -s "$backup/button.py" "$button"
report executable test -x "$button"
report launcher cmp -s "$backup/uu-screen-switch.desktop" "$launcher"
report multiscreen grep -zqx 'UU_X11_MULTISCREEN=1' "/proc/$pid/environ"
report runtime grep -zq '^XDG_RUNTIME_DIR=.' "/proc/$pid/environ"
report same_process test "$(systemctl --user show "$unit" -p MainPID --value)" = "$pid"
exit "$issues"
