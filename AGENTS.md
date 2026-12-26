# Repository Guidelines

## Agent skills

### Issue tracker

GitHub Issues. See `docs/agents/issue-tracker.md`.

### Triage labels

See `docs/agents/triage-labels.md`.

### Domain docs

`GLOSSARY.md`, ADRs in `docs/adr/`. See `docs/agents/domain.md`.

## Development workflow

Git Flow + Conventional Commits (`gitflow.toml`); process in `docs/agents/git-flow.md`.

Short-lived branches (`feature/*`, `release/*`, `hotfix/*`) are deleted **only** by GitHub Actions when their linked issues close. Never merge PRs with `--delete-branch`, and never delete them via `git push --delete` or the API. Merge feature/release/hotfix PRs with squash; merge `main` → `develop` sync PRs with a merge commit.

Every task runs through the root `Makefile` (`make help`); run `make check` before pushing.

Judgment-only rules from `~/.claude/rules/` are enforced as auto mode soft deny in `auto-mode.toml` (`make auto-mode` syncs them; see `docs/agents/auto-mode.md`).
