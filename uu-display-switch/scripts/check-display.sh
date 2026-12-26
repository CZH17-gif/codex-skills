#!/usr/bin/env bash
# Read-only, for the logged-in Linux desktop user. Print only display metadata.
set -eu
export LC_ALL=C
unit=uuremote-native.service
since=${1:-5 minutes ago}
printf 'session=%s\n' "${XDG_SESSION_TYPE:-unknown}"
if [[ ${XDG_SESSION_TYPE:-} = x11 && -n ${DISPLAY:-} ]]; then
    xrandr --listactivemonitors || echo 'monitor query failed'
fi
if ! systemctl --user is-active --quiet "$unit"; then
    echo 'No active uuremote-native user service. Check the selected host implementation.'
    exit 2
fi
pid=$(systemctl --user show "$unit" -p MainPID --value)
if [[ ! $pid =~ ^[1-9][0-9]*$ || ! -r /proc/$pid/environ ]]; then
    echo 'Cannot inspect service process'
    exit 3
fi
if grep -zqx 'UU_X11_MULTISCREEN=1' "/proc/$pid/environ"; then
    echo 'UU_X11_MULTISCREEN=1 in process environment'
else
    echo 'No explicit process flag. Check host env.conf and actual monitor inventory.'
fi
if cmp -s "/proc/$pid/exe" "$HOME/.local/bin/uuremote-server"; then
    echo 'running executable matches user installation'
fi
set -o pipefail
journalctl --user -u "$unit" --since "$since" --no-pager -o cat |
    awk 'match($0, /X11 screen selected: id=[0-9]+ source=[0-9]+x[0-9]+[+][0-9]+[+][0-9]+|Desktop encoder: display=[.:0-9]+ source=[0-9]+x[0-9]+|Capture setting request:|Screen switch (rejected|failed)|Display request: text=(true|false) current=[0-9]+ target=(Explicit\([0-9]+\)|Omitted)|Display action outside selection: kind=[78] text=(true|false)/) {
        time=($1 ~ /^\[[0-9-]+T[0-9:]+Z$/ ? substr($1,2) : "-")
        print time, substr($0,RSTART,RLENGTH); n++
    } END {if (!n) print "No matching events in this interval"}' | tail -n 36
