# SmartNutri V2.1 project instructions

## Authority and scope

- Before the first work batch, read all of MASTER_PLAN.md. Before each later batch, read the relevant plan sections, docs/progress.md, and the latest phase report. Re-read the full plan whenever it changes or project context is uncertain.
- Follow this authority order: owner-approved scope changes, MASTER_PLAN.md, the current Main Brain execution prompt, then documented decisions. Surface conflicts and request a decision when needed.
- The owner selected a greenfield implementation in this workspace. This supersedes the former repository migration, Phase 00A recovery, and Phase 00B cleanup route. Keep the former repository, its worktrees, datasets, models, and research artifacts untouched. Historical results are not results of this implementation.
- Do not change the agreed architecture or expand scope without approval. Do not implement a product feature in an initialization or audit batch.

## Work and evidence

- Work through ordered packages with explicit, measurable checkpoints. Preserve existing user files and inspect the exact target before editing.
- Distinguish planned, implemented, tested, and verified work. Record commands, exits, sources, results, limitations, and omissions. Never invent metrics, screenshots, hardware measurements, contributions, or completed phases.
- Run only checks authorized by the current task and plan. Do not install, upgrade, remove, or repair dependencies, train models, flash firmware, accept licenses, or download datasets unless the active phase explicitly authorizes that work.
- Do not add empty tests or placeholder services. Do not commit credentials, private diagnostics, downloaded datasets, model weights, or build output.
- Keep changes inside this workspace. Never modify the master plan to conceal a conflict. Stop on an unexpected repository boundary, secret exposure, unexplained user-file mutation, unsafe operation, or material scope decision.

## Git protocol for every batch

- At batch start, confirm the workspace root, branch, HEAD, and working-tree status. Preserve user changes.
- Review the exact diff and relevant checks before creating a small, accurate commit for each batch that changes files. Stage explicit paths only. Never use broad staging, rewrite prior work, bypass hooks/signing policy, or create an empty commit.
- Use the configured Git identity; never invent an identity or change global Git settings. Keep commits local. Do not add a remote, push, publish, or open a pull request without owner authorization.
- End each batch with the commit SHA, final status, evidence, and remaining gates. A read-only batch has no new commit.
