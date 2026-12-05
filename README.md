# Checkpointed Research

A local checkpoint CLI and skill for resuming long-running research with verifiable evidence. Divide work into ordered units, save a report and source ranges for each unit, and resume from the first unfinished unit. Files are hashed and checked for drift; commits are ordered, atomic, and idempotent.

## Quick start

Requires Python 3.10+; no third-party packages, credentials, or network. Run these commands from the repository root:

~~~sh
python scripts/checkpoint.py init --state-dir .checkpoint-state/demo --plan examples/plan.json
python scripts/checkpoint.py commit --state-dir .checkpoint-state/demo --unit input --result examples/result-1.md --read examples/source.txt:1:2
python scripts/checkpoint.py verify --state-dir .checkpoint-state/demo
python scripts/checkpoint.py commit --state-dir .checkpoint-state/demo --unit output --result examples/result-2.md --read examples/source.txt:3:3
python scripts/checkpoint.py verify --state-dir .checkpoint-state/demo
python -B -m unittest discover -s tests -v
~~~

The first verification reports one completed unit and 'output' as the next unit. The final verification reports 'completed'. Run the demo with a fresh state directory if you want to start again. For real work, add absolute file paths to the plan's optional 'sources' list to pin source bytes at initialization. Paths in the saved state are absolute: keep state and evidence local, and replace the workspace scope deliberately if files move. Source ranges are caller-declared; hashes do not validate the correctness of a conclusion or prove anyone read the source.

## Layout

- scripts/: standard-library CLI
- tests/: behavioral tests
- examples/: synthetic inputs and reports
- SKILL.md and agents/: original Codex-facing skill and metadata; the CLI works on its own

## Grok Build demo: verified across two live sessions

From a new session, ask your coding agent to run the 'verify' command, inspect only the next unit's materials, then write a result for review before committing. To demo recovery, close the first session after the 'input' commit and continue in a second session. This repository does not ship a Grok provider integration. The [live verification report](examples/grok-build/live-verification.md) shows two authenticated Grok Build sessions, completed work (2/2), and a controlled source-drift rejection. No scheduling or quota monitoring is implemented.

See the [two-session recipe](examples/grok-build/README.md). The project was created with Codex assistance. Original project code is licensed under MIT.

## Related projects

- [oss-project-due-diligence](https://github.com/fushui-ui/oss-project-due-diligence)
- [dsh-memory-skills](https://github.com/fushui-ui/dsh-memory-skills)
