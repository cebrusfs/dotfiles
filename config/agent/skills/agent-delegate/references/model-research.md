# Model selection research

Maintenance notes for [model selection](../SKILL.md#model-selection).
Update this snapshot in place when reviewing routing. Use file history for
earlier reviews. Keep research metadata and sources out of the runtime prompt.
Compare cost per accepted result across repeated equivalent tasks. Record
the model, effort and acceptance check. Count lead and worker context,
retries and verification, including shared totals only once. Missing usage
is unknown.

| Last reviewed | Researcher | Scope |
|---|---|---|
| 2026-12-24 | Antigravity & Claude Code | Tier map and lead/design/execution routing across all three clients |
| 2026-12-22 | Claude Code | Vendor guidance, independent tests and the local Codex catalog, with a separate check of each claim |
| 2026-12-19 | Codex | Antigravity shared quota groups |
| 2026-12-12 | Codex | Reddit threads. A 2026-12-22 recheck could not open them. |

Effort names are calibrated per model. The same level on another model or
generation is a different setting, so choose it again when the model changes.

## Tier map

Local choice, 2026-12-24. Recheck when a model or plan changes.

| Client | Lead | Design | Execution |
|---|---|---|---|
| Codex | GPT-6.2 Sol medium | GPT-6.3 Astra medium or high | GPT-6.2 Sol medium |
| Claude Code | Opus 5.6 medium | Opus 5.6 high (fresh context) | Sonnet 5.6 |
| Antigravity | Orchestrator (Neon) | Gemini Neon high or xhigh | Gemini Helium high |

Choose the design worker across plans by headroom. Use Fable only when the
plan includes it without extra usage credits.

## Official guidance

### OpenAI

- The [model guide](https://learn.chatgpt.com/docs/model-selection) starts most
  tasks on GPT-6.2 Sol. Its balanced choices are Sol medium for features and
  debugging, Sol high for migrations and GPT-6.1 Terra low for a well-scoped
  bug. GPT-6 Luna low covers small edits and field extraction with a clear
  expected result. GPT-6.3 Astra extra high is the quality-first choice for
  most software work.
- The [subagent guide](https://learn.chatgpt.com/docs/agent-configuration/subagents)
  uses Sol for everyday agents and Astra for investigations across services.
  Under an Astra or Sol lead it starts with the same model and effort, then
  adjusts per subtask. It starts explicit Luna workers at high. It names
  reviewers as a use for high effort, while its sample reviewer runs Sol at
  medium.
- A subagent with no configured model or effort inherits the parent's. Since
  [Codex CLI 0.178.0](https://github.com/openai/codex/releases/tag/rust-v0.178.0),
  new chats with no configured model default to Astra for eligible accounts.
- [Codex credits](https://learn.chatgpt.com/docs/pricing) per 1M input/output
  tokens: Astra 200/1,000, Sol 50/250, Terra 25/125, Luna 2.5/12.5. Models use
  different token counts per task, so these are not cost-per-task ratios.

The batch exception for lightweight models is a local choice.

### Anthropic

- In [Claude Code](https://code.claude.com/docs/en/model-config) v2.1.354 and
  later, the Anthropic API aliases resolve to Opus 5.6, Sonnet 5.6, Haiku 5.5
  and Fable 5.2. Enterprise plans default to Opus 5.5, and 5.6 is off until an
  admin allows it. Most cloud providers resolve `haiku` to Haiku 4.5.
- Claude Code defaults all four to medium effort.
- A [playbook](https://claude.dev/blog/getting-the-most-out-of-opus-5-6/) for
  5.6 starts common features and bug fixes on Opus 5.6 medium, tries low when
  you read every response, and uses Fable 5.2 for large agent teams or days of
  unattended work. The
  [platform matrix](https://platform.claude.com/docs/en/about-claude/models/choosing-a-model)
  puts bug fixes on Sonnet 5.6, so that choice stays local.
- Fable can bill to usage credits depending on the plan. With `claude -p` it
  does so [without asking](https://code.claude.com/docs/en/model-config#fable-and-usage-credits).
- `opusplan` runs Opus in Plan Mode and Sonnet in execution, but mid-session
  model switches split prompt caches; `advisorModel` / `--advisor` is
  deprecated starting 2027-01-05 UTC (verified 2026-12-24 with Claude Code
  2.1.356 docs), so avoid building durable workflows on it.

Documented behavior to cover in a brief:

| Worker | Watch for |
|---|---|
| [Opus 5.6](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5-6) | May treat another agent's warning as a rule and leave work unfinished. Can spend long on tests and builds. State which rules bind and how much testing is wanted. |
| [Sonnet 5.6](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-sonnet-5-6) | Checks less at lower effort, sometimes omits details from reports or makes unrequested changes. Ask for every change, failure and untested part, and inspect the diff. |
| [Haiku 5.5](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-haiku-5-5) | At low and medium, sometimes reports code as done without running a check. Name the required check. |
| [Fable 5.2](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5-2) | Plans and orchestrates well in early tests. Stops early more often at low and medium. At levels such as xhigh and max it can start subagents to review its own work. |

### Google

- The [model guide](https://antigravity.google/docs/models/) recommends
  Orchestrator for most development, Gemini Neon or Carbon when every step
  needs deep reasoning, and Gemini Helium or Hydrogen for well-defined work
  that needs no separate plan. A lead that has already planned can send
  bounded work straight to Helium or Hydrogen.
- [Helium](https://antigravity.google/blog/gemini-helium-in-google-antigravity/)
  launched on 2026-12-18 for focused execution and parallel subagents, with
  low, medium, high (default) and xhigh.
- Orchestrator pairs a planner with an executor. `--effort` does not apply to
  it. Effort levels vary by model.
- Partner models include Claude Opus and Sonnet 5.5, not 5.6. A change of CLI
  alone may still leave two reviewers using the same model family.

## Independent tests

None of these used Opus 5.6 or Sonnet 5.6 as a delegated worker.

- [AI Coding Daily](https://aicodingdaily.com/leaderboard) (36 ticket-sized
  prompts, read 2026-12-22) scored Sol 86 at low and 88 at medium and high,
  Luna 60 at medium and 74 at high, Haiku 5.5 high 74, and Terra 69 at medium.
  Terra's price does not place it between Luna and Sol on coding quality.
- [Artificial Analysis](https://artificialanalysis.ai/agents/coding-agents/comparisons/codex-vs-opencode)
  (read 2026-12-22) scored Sol 37 at low, 45 at medium and 47 at high in
  Codex. The two disagree on Sol at low, so medium is the safer start. Astra
  medium tied Sol xhigh at 50 and finished sooner. Luna max scored 26 and took
  23.5 minutes per task.
- In an [Angular build](https://angular.love/is-the-cheaper-model-really-more-cost-efficient-claude-haiku-5-5-vs-sonnet-5-5)
  (15 runs each, 2026-12-18), Haiku 5.5 cost about half as much as Sonnet 5.5
  and passed about as often. It took about twice as long at the median, had a
  far worse worst run and usually hit context compaction. Keep Haiku tasks
  small.
- Delegation does not save money by itself. Anthropic's
  [134-task test](https://platform.claude.com/docs/en/about-claude/models/optimizing-for-cost-and-intelligence)
  found Haiku 5.5 workers under Opus 5.5 about equal to lowering Opus effort.
  A [small Fable 5.2 test](https://github.com/DannyMac180/fable-advisor/blob/HEAD/docs/measurements.md)
  never found a lead with Opus 5.5 workers cheaper than Fable alone. Delegate
  for parallel work, isolation, independent review or plan balance.

## Community observations

These are user reports. The costs and outcomes depend on the workload.

- [Astra leading Sol and Luna](https://www.reddit.com/r/codex/comments/1wqwkza/astra_ultra_with_solluna_subagents_has_been/)
  worked for narrow lookups. [Other users](https://www.reddit.com/r/codex/comments/1yez8n9/anybody_using_6_luna_high_and_61_terra_mediumhigh/)
  reported losing time waiting for Luna. Check elapsed time as well as usage.
- A [24-task Sol comparison](https://www.reddit.com/r/codex/comments/1y8k3e4/how_62_vs_61_vs_6_sol_behaves_on_tasks_from_my/)
  reported more hidden-test passes with 6.2 than 6.1, alongside higher
  median cost with skills and subagents enabled. The setup changed how often
  agents delegated, so this does not isolate worker performance.
- In a [Three.js migration](https://www.reddit.com/r/ClaudeCode/comments/1y9787s/an_experiment_with_sonnet_high_vs_haiku_high/),
  Haiku handled fixture edits but missed an object lifetime bug and tested
  for the faulty behavior. The author reported effort but omitted model versions.
  Check intended behavior independently when a worker also writes the tests.

## Local evidence

On 2026-12-22, `codex debug models` and its `--bundled` catalog (CLI 0.179.0)
both listed GPT-6.3 Astra, GPT-6.2 Sol, GPT-6.1 Terra and GPT-6 Luna. Luna
offers low to max and no ultra.

In a synthetic six-item batch on 2026-12-13, `gpt-6-luna` high
identified both missing labels but returned an inconsistent completion
count. This illustrates the value of independent checks. One example
cannot establish a model's error rate or relative cost.
