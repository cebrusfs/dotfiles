#!/usr/bin/env bash
# commit-nudge: on turn end, continue once when an unnamed jj change has enough
# tracked paths to suggest a missed local commit. Generic: no project layout baked in.
#
# Optional per-project ignore:
#   <project>/.agents/commit-nudge-ignore
#   <project>/.claude/commit-nudge-ignore
#   one path prefix per line, e.g. sticky local junk like `config/iterm2/`.

hook_input=$(cat)
# Only the lead owns commits and the shared reminder fingerprint.
[ "${AGENT_DELEGATE_WORKER:-}" = 1 ] && exit 0
stop_hook_active=false
if command -v jq >/dev/null 2>&1; then
    if printf '%s' "$hook_input" | jq -e '.stop_hook_active == true' >/dev/null 2>&1; then
        stop_hook_active=true
    fi
elif printf '%s' "$hook_input" | grep -q '"stop_hook_active"[[:space:]]*:[[:space:]]*true'; then
    stop_hook_active=true
fi

[ "$stop_hook_active" = true ] && exit 0

# A named @ can already be the deliverable. Check before snapshotting edits.
description_state=$(jj --ignore-working-copy log -r @ --no-graph \
    -T 'if(description.trim(), "named", "unnamed")' 2>/dev/null) || exit 0
[ "$description_state" = unnamed ] || exit 0

project_root=$(jj root 2>/dev/null) || exit 0
cd "$project_root" || exit 0

paths=$(jj st 2>/dev/null | sed -n 's/^[A-Z] //p')
[ -n "$paths" ] || exit 0

apply_ignore_file() {
    local ignore_file=$1
    local patterns

    [ -f "$ignore_file" ] || return 0
    patterns=$(sed '/^[[:space:]]*$/d; /^[[:space:]]*#/d' "$ignore_file")
    [ -n "$patterns" ] || return 0

    paths=$(
        printf '%s\n' "$paths" |
            PATTERNS="$patterns" awk '
                BEGIN {
                    n = split(ENVIRON["PATTERNS"], ignored, "\n")
                }
                {
                    keep = 1
                    for (i = 1; i <= n; i++) {
                        if (index($0, ignored[i]) == 1) {
                            keep = 0
                            break
                        }
                    }
                    if (keep) {
                        print
                    }
                }
            '
    )
}

[ -n "${AGENT_COMMIT_NUDGE_IGNORE:-}" ] && apply_ignore_file "$AGENT_COMMIT_NUDGE_IGNORE"
apply_ignore_file "$project_root/.agents/commit-nudge-ignore"
apply_ignore_file "$project_root/.claude/commit-nudge-ignore"

paths=$(printf '%s\n' "$paths" | sed '/^$/d')
[ -n "$paths" ] || exit 0

path_count=$(printf '%s\n' "$paths" | wc -l | tr -d ' ')
min_paths=${AGENT_COMMIT_NUDGE_MIN_PATHS:-2}
case "$min_paths" in
'' | *[!0-9]*)
    min_paths=2
    ;;
esac
[ "$path_count" -ge "$min_paths" ] || exit 0

tracked_paths=()
while IFS= read -r path; do
    tracked_paths+=("$path")
done <<<"$paths"

dir_count=$(
    printf '%s\n' "$paths" |
        while IFS= read -r path; do
            dirname "$path"
        done |
        sort -u |
        wc -l |
        tr -d ' '
)

hash_stdin() {
    if command -v shasum >/dev/null 2>&1; then
        shasum | awk '{print $1}'
    elif command -v sha256sum >/dev/null 2>&1; then
        sha256sum | awk '{print $1}'
    else
        cksum | awk '{print $1}'
    fi
}

state_base=${AGENT_HOOK_STATE_HOME:-}
if [ -z "$state_base" ]; then
    if [ -n "${XDG_STATE_HOME:-}" ]; then
        state_base="$XDG_STATE_HOME/agent-hooks"
    elif [ -n "${HOME:-}" ]; then
        state_base="$HOME/.local/state/agent-hooks"
    else
        state_base="${TMPDIR:-/tmp}/agent-hooks"
    fi
fi

project_key=$(printf '%s' "$project_root" | hash_stdin)
fingerprint=$(
    {
        printf '%s\n' "$paths"
        jj diff --git -- "${tracked_paths[@]}" 2>/dev/null ||
            jj diff -- "${tracked_paths[@]}" 2>/dev/null ||
            true
    } | hash_stdin
)
state_dir="$state_base/commit-nudge"
state_file="$state_dir/$project_key"
previous=""
[ -f "$state_file" ] && previous=$(sed -n '1p' "$state_file")
mkdir -p "$state_dir" 2>/dev/null || exit 0
printf '%s\n' "$fingerprint" >"$state_file" 2>/dev/null || exit 0
[ "$previous" = "$fingerprint" ] && exit 0

dir_word=directories
[ "$dir_count" = 1 ] && dir_word=directory

message="Commit nudge: jj @ has ${path_count} tracked change(s) across ${dir_count} ${dir_word}. If this turn completed work, follow the project VCS rules: check jj log -r 'trunk()..@' for an unpushed commit that already owns this topic and squash into it; commit a new topic only if none does — include only files you changed for the task. If leaving changes uncommitted is intentional, say why (pre-existing, unsafe to isolate, or intentionally incomplete)."
escaped_message=$(printf '%s' "$message" | sed 's/\\/\\\\/g; s/"/\\"/g')

printf '{"decision":"block","reason":"%s"}\n' "$escaped_message"
exit 0
