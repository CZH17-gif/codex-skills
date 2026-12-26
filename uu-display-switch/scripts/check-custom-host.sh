#!/usr/bin/env bash
# Read-only. Recognizes the documented local build, never executes backup code.
set -euo pipefail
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
for dir in "$HOME"/.local/state/uuremote/host-backups/{native,display}-*; do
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
if [[ ${backup##*/} = display-* ]]; then
    echo 'host=legacy-single-canvas'
    exit 5
fi
echo 'host=accepted-native-build'
issues=0
report() {
    local label=$1
    shift
    if "$@"; then echo "$label=ok"; else echo "$label=check"; issues=1; fi
}
absent() { [[ ! -e $1 && ! -L $1 ]]; }
report no_overlay_helper absent "$button"
report no_overlay_launcher absent "$launcher"
# Only check the known files. Never take a path or command from a manifest.
check_source() {
    local expected filename digest
    [[ -f $backup/$1 && -r $backup/sources.sha256 ]] || return 1
    while read -r expected filename; do
        [[ $filename = "$1" && $expected =~ ^[0-9a-f]{64}$ ]] || continue
        digest=$(sha256sum < "$backup/$1") || return 1
        [[ ${digest%% *} = "$expected" ]]
        return
    done < "$backup/sources.sha256"
    return 1
}
report input_patch check_source mobile.patch
report display_patch check_source native.patch
report multiscreen grep -zqx 'UU_X11_MULTISCREEN=1' "/proc/$pid/environ"
if journalctl --user -u "$unit" "_PID=$pid" --since "${1:-5 minutes ago}" --no-pager -o cat 2>/dev/null |
    awk '/Native X11 dual video started/{starts++}
         /Native pointer screen: Some\(0\)/{a=1}
         /Native pointer screen: Some\(1\)/{b=1}
         END {printf "recent_dual_starts=%d pointer_ids_observed=%d\n",starts,a+b}'
then :
else
    echo 'recent_events=unavailable'
fi
report same_process test "$(systemctl --user show "$unit" -p MainPID --value)" = "$pid"
exit "$issues"
