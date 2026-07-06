#!/usr/bin/env bash
# Run a batch of delegated tasks across accounts and exit once, so the lead
# wakes once. No model waits, assigns work or passes results along.
#
# Usage: run-batch.sh [-r] <job> <owner>[+<reviewer>]:<tasks>...
#   Each argument is one slot. It takes up to <tasks> tasks, one at a time.
#   -r returns a failed task to its queue once. Only for batches in which no
#      worker can write, because a partial edit must be inspected first.
#
#   <job>/todo/<task>.md            a brief any account may take
#   <job>/todo/<account>/<task>.md  a brief only that owner may take
#   <job>/run-<account>             owner launcher: run-<account> <dir> [<session>]
#   <job>/review-<account>          reviewer launcher, same arguments (read-only)
#                                   Both read <dir>/brief.md, write <dir>/report.md
#                                   and <dir>/session, and succeed only if the
#                                   client's report check passes.
#   <job>/diff                      optional, prints the changes: diff <task-dir>
#   <job>/board.md                  one line per result, plus corrections by the lead
set -u
usage() { sed -n 's/^# Usage: /usage: /p' "$0" >&2 && exit 2; }
retry=
[ "${1-}" = -r ] && retry=1 && shift
[ $# -ge 2 ] || usage
job=$(cd "$1" && pwd -P) || exit 2
shift
board=$job/board.md

post() { # post <task-dir> <text>
    local dir=$1 line
    shift
    line="- $*"
    printf '%s\n' "$line" >"$dir/result"
    printf '%s\n' "$line" >>"$board" 2>/dev/null || true
}
# Models may set a mark in bold. A list item or code span only mentions it.
plain() { tr -d '*' <"$1/report.md" | grep '[^[:space:]]'; }
asks() { plain "$1" | grep -q '^[[:space:]]*QUESTION:'; }
approves() { plain "$1" | head -n 1 | grep -qE '^[[:space:]]*OK\.?[[:space:]]*$'; }

run() { # run <launcher> <dir> [<session>]
    local launcher=$1 dir=$2
    shift
    "$launcher" "$@" </dev/null >"$dir/launch.log" 2>&1 && [ -s "$dir/report.md" ]
}

# mkdir skips names already taken. The .claim file is the lock, because uutils
# mkdir (Ubuntu 26.04) can succeed for two slots at once. Under noclobber the
# shell creates the file with O_EXCL, so only one slot can.
claim() { # claim <owner>, sets claimed_dir and claimed_queue
    local file dir
    for file in "$job/todo/$1"/*.md "$job"/todo/*.md; do
        dir=$job/$(basename "$file" .md)
        if [ ! -e "$file" ] || ! mkdir "$dir" 2>/dev/null; then continue; fi
        (set -C && : >"$dir/.claim") 2>/dev/null || continue
        mv "$file" "$dir/brief.md"
        claimed_dir=$dir
        claimed_queue=${file%/*}
        return 0
    done
    return 1
}

requeue() { # requeue <task-dir> <queue-dir> <name>
    local dst=$2/$3-retry.md
    [ "${3%-retry}" = "$3" ] && [ ! -e "$dst" ] || return 0
    cp "$1/brief.md" "$dst"
}

review_brief() { # review_brief <task-dir> <report-dir>
    cat <<-'TEXT'
	You review another worker's result and see it for the first time. Change nothing.
	Check it against the acceptance checks in the brief below. Reply with at most five
	findings, most serious first, each with evidence that lets the worker reproduce
	it. Without findings, make the first line OK and nothing else. A check you cannot
	run here is not a finding, so name it below the OK. If only the lead can decide
	something, add one line starting with QUESTION:.
	TEXT
    printf '\n# Brief\n\n'
    cat "$1/brief.md"
    printf '\n# Report\n\n'
    cat "$2/report.md"
    [ -f "$job/diff" ] && [ -x "$job/diff" ] || return 0
    printf '\n# Changes\n\n'
    "$job/diff" "$1" </dev/null
}

fix_brief() { # fix_brief <review-dir>
    cat <<-'TEXT'
	A reviewer on another account returned the findings below. They can be wrong, so
	verify each one first. Fix the confirmed ones within your brief and rerun its
	checks. Report the full result again, with what you changed and what you reject,
	each with evidence. If only the lead can decide something, write one line starting
	with QUESTION: and end your turn.
	TEXT
    echo
    cat "$1/report.md"
}

# Two review rounds at most. The second one looks at the revised result.
review() { # review <task-dir> <owner> <reviewer>, prints outcome; returns 1 if owner fails
    local task=$1 owner=$2 reviewer=$3 latest=$1 round check
    for round in 1 2; do
        check=$task/review-$round
        mkdir "$check"
        review_brief "$task" "$latest" >"$check/brief.md" 2>"$check/launch.log" || {
            echo "UNREVIEWED, see $check"
            return 0
        }
        run "$job/review-$reviewer" "$check" || { echo "UNREVIEWED, see $check" && return 0; }
        asks "$check" && echo "ASKS, see $check/report.md" && return 0
        approves "$check" && echo "DONE after review $round, see $latest/report.md" && return 0
        [ "$round" = 2 ] && echo "UNRESOLVED, see $check/report.md" && return 0
        latest=$task/fix-$round
        mkdir "$latest"
        fix_brief "$check" >"$latest/brief.md"
        run "$job/run-$owner" "$latest" "$(cat "$task/session")" || {
            echo "FAILED, slot closed, see $latest"
            return 1
        }
        asks "$latest" && echo "ASKS, see $latest/report.md" && return 0
    done
}

slot() { # slot <owner> <reviewer or empty> <tasks>
    trap - TERM INT HUP
    set +m
    local dir queue name outcome
    for _ in $(seq "$3"); do
        claim "$1" || return 0
        dir=$claimed_dir
        queue=$claimed_queue
        name=${dir##*/}
        if ! run "$job/run-$1" "$dir"; then
            post "$dir" "$name ($1): FAILED, slot closed, see $dir"
            # A closed slot leaves the rest to accounts that still work.
            [ -n "$retry" ] && requeue "$dir" "$queue" "$name"
            return 0
        elif asks "$dir"; then
            post "$dir" "$name ($1): ASKS, see $dir/report.md"
        elif [ -n "$2" ]; then
            if outcome=$(review "$dir" "$1" "$2"); then
                post "$dir" "$name ($1+$2): $outcome"
            else
                post "$dir" "$name ($1+$2): $outcome"
                [ -n "$retry" ] && requeue "$dir" "$queue" "$name"
                return 0
            fi
        else
            post "$dir" "$name ($1): DONE, see $dir/report.md"
        fi
    done
}

summary() {
    local brief dir name missing=0
    for brief in "$job"/*/brief.md; do
        [ -e "$brief" ] || continue
        dir=${brief%/brief.md}
        name=${dir##*/}
        [ "$name" = todo ] && continue
        if [ -s "$dir/result" ]; then
            cat "$dir/result"
        else
            printf -- '- %s: NO RESULT, inspect %s\n' "$name" "$dir"
            missing=1
        fi
    done
    find "$job/todo" -name '*.md' | sed 's/^/- not started: /'
    return "$missing"
}

stop() {
    trap '' TERM INT HUP
    set +m
    local pgid i=0 active=() next=()
    while IFS= read -r pgid; do
        [ -n "$pgid" ] && active+=("$pgid")
    done <<<"$(jobs -pr)"
    for pgid in ${active[@]+"${active[@]}"}; do
        kill -TERM -- "-$pgid" 2>/dev/null || true
    done
    while [ "${#active[@]}" -gt 0 ] && [ "$i" -lt 15 ]; do
        next=()
        for pgid in "${active[@]}"; do
            kill -0 -- "-$pgid" 2>/dev/null && next+=("$pgid")
        done
        active=(${next[@]+"${next[@]}"})
        [ "${#active[@]}" -eq 0 ] && break
        sleep 0.2
        i=$((i + 1))
    done
    for pgid in ${active[@]+"${active[@]}"}; do
        kill -KILL -- "-$pgid" 2>/dev/null || true
    done
    wait 2>/dev/null || true
    summary || true
    exit 130
}

need_launcher() {
    [ -f "$1" ] && [ -x "$1" ] || { echo "missing launcher: $1" >&2 && exit 2; }
}

for spec; do
    accounts=${spec%:*}
    [[ $spec =~ ^[^+:]+(\+[^+:]+)?:[1-9][0-9]*$ ]] || usage
    need_launcher "$job/run-${accounts%%+*}"
    [[ $accounts == *+* ]] && need_launcher "$job/review-${accounts#*+}"
done
[ -e "$board" ] || touch "$board" 2>/dev/null || true
trap stop TERM INT HUP
set -m
for spec; do
    accounts=${spec%:*} reviewer=
    [[ $accounts == *+* ]] && reviewer=${accounts#*+}
    slot "${accounts%%+*}" "$reviewer" "${spec##*:}" &
done
set +m
wait
trap - TERM INT HUP
summary
