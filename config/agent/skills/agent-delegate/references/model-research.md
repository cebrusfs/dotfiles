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
| 2026-12-19 | Codex | Antigravity model selection, effort and shared quota groups |
| 2026-12-12 | Codex (GPT-6, exact variant unavailable) | Source checks and synthesis |
| 2026-12-12 | `gpt-6.2-sol`, medium | Independent check of the two vendors' model and effort guidance |
| 2026-12-12 | `gpt-6.1-sol`, medium | Separate searches of r/codex and r/ClaudeCode |

## Official guidance

- OpenAI's [model guide](https://learn.chatgpt.com/docs/model-selection)
  places GPT-6 Luna low on extraction and simple edits. Its
  [subagent guide](https://learn.chatgpt.com/docs/agent-configuration/subagents)
  suggests starting explicit Luna workers at high. It uses GPT-6.2 Sol for
  routine tool use and GPT-6.3 Astra for investigations spanning services.
  The batch exception and review effort are local choices.
- Claude Code's [model guide](https://code.claude.com/docs/en/model-config)
  distinguishes simple Haiku tasks, bounded Sonnet work and complex Opus
  work. Aliases vary by provider. The reviewed Anthropic API defaults were
  Haiku, Sonnet and Opus 5.5. [Haiku 5.5](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-haiku-5-5)
  can skip checks at lower effort. [Fable 5.2](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5-2)
  can plan and delegate effectively, with extra review calls at higher effort.
- Google's [model guide](https://antigravity.google/docs/models/) lists
  Gemini and partner models by plan. Effort levels vary by model.
  Orchestrator pairs a planner with an executor and has its own effort
  controls. A change of CLI alone may still leave two reviewers using
  the same model family.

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

The native model list and `codex debug models` (CLI 0.177.1) included the
selected models and efforts. The bundled offline catalog omitted GPT-6.3
Astra. In a synthetic six-item batch on 2026-12-13, `gpt-6-luna` high
identified both missing labels but returned an inconsistent completion
count. This illustrates the value of independent checks. One example
cannot establish a model's error rate or relative cost.
