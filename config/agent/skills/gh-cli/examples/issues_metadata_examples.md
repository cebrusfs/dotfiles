# GitHub CLI examples

Run in the target repository. Set an explicit `--limit` on lists and
describe results as a sample if the limit could truncate them.

## Threads and relationships

For several issues, request just the fields needed per issue. The first
example emits one JSON object per thread, including paginated comments.

```bash
for n in 12 15 16; do
    gh issue view "$n" --json number,title,state,author,createdAt,body,comments || exit 1
done

gh issue list --limit 20 --json number,parent,subIssues,blockedBy,blocking
```

For a truncated relationship, fetch all pages of that connection. Use
`dependencies/blocked_by` for prerequisites, `dependencies/blocking` for
downstream issues or `sub_issues` for children. Preserve URLs since numbers
can repeat across repositories. Discard partial output on failure.

```bash
set -o pipefail
gh api --paginate --slurp 'repos/{owner}/{repo}/issues/12/dependencies/blocked_by' |
    jq '[.[][] | {number,title,state,html_url}]'
```

## Editing existing relationships

Independent examples for authorized changes. Check each child's current
parent before attaching it. Both directions describe the same relationship.

```bash
# Issue 7 blocks issue 12.
gh issue edit 7 --add-blocking 12
gh issue edit 7 --remove-blocking 12

gh issue view 15 --json parent
gh issue edit 15 --parent 3
gh issue edit 15 --remove-parent
gh issue edit 3 --add-sub-issue 15,16
gh issue edit 3 --remove-sub-issue 15,16
```

## Filtering and reports

```bash
gh issue list --state closed --label bug --limit 30 --json number,title,closedAt
gh issue list --author octocat --limit 30 --json number,title
gh issue list --search '"out of memory" label:high-priority label:bug' --limit 30 --json number,title
gh issue list --limit 30 --json labels --jq '[.[].labels[].name] | unique[]'

# Compact report
gh issue list --limit 20 --json number,state,title,labels,assignees --jq '
  .[] | ["#\(.number) [\(.state)]", .title, (.labels | map(.name) | join(",")),
          (.assignees | map("@" + .login) | join(","))] | map(select(length > 0)) | join(" ")'

# Markdown table
gh issue list --limit 20 --json number,state,title,labels,assignees --jq '
  "| ID | State | Title | Labels | Assignees |", "|---|---|---|---|---|",
  (.[] | [.number, .state, .title, (.labels | map(.name) | join(", ")),
          (.assignees | map(.login) | join(", "))]
   | map(tostring | split("|") | join("&#124;")) | "| " + join(" | ") + " |")'

gh issue list --limit 30 --json number,title,assignees --jq '
  .[] | [.number, .title, (.assignees | map(.login) | join(", "))] | @tsv'
```

## Pull requests

```bash
gh pr list --base main --limit 30 --json number,title,headRefName

# Returned PRs with a failed check run or failure/error commit status
gh pr list --state open --limit 30 --json number,title,statusCheckRollup --jq '
  .[] | select(any(.statusCheckRollup[]?;
    .conclusion == "FAILURE" or .state == "FAILURE" or .state == "ERROR"))
  | [.number, .title] | @tsv'

# Returned PRs merged in the past seven days, comparing UTC instants
gh pr list --state merged --limit 100 --json number,title,mergedAt --jq '
  .[] | select(.mergedAt and ((.mergedAt | fromdateiso8601) >= (now - 7*24*3600)))
  | [.number, .title, .mergedAt] | @tsv'
```

[Native issue flags](https://cli.github.com/manual/gh_issue_edit),
[query limits](https://github.com/cli/cli/blob/v2.106.0/api/query_builder.go#L433-L444)
and [comment pagination](https://github.com/cli/cli/blob/v2.106.0/pkg/cmd/issue/view/http.go)
verified with gh 2.106.0 on 2026-12-12.
