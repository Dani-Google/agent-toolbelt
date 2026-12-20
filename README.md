<div align="center">

<h1><img src="assets/mark.svg" width="42" alt=""> agent-toolbelt</h1>

<a href="https://github.com/metraflaxtech-png/agent-toolbelt/actions/workflows/validate-skills.yml"><img alt="Validate skills on main" src="https://github.com/metraflaxtech-png/agent-toolbelt/actions/workflows/validate-skills.yml/badge.svg?branch=main"></a>
<a href="LICENSE"><img alt="MIT license" src="https://img.shields.io/badge/license-MIT-blue.svg"></a>
<a href=".github/workflows/validate-skills.yml"><img alt="CI runs on Python 3.12 and Linux" src="https://img.shields.io/badge/CI%20runtime-Python%203.12%20%7C%20Linux-413075.svg"></a>

<p><strong>Preview skill installs before changing a project.</strong></p>

<img src="assets/hero.svg" alt="Installer dry run marks an edited rule REPLACE, an identical rule UNCHANGED, and a missing rule CREATE." width="960">

</div>

A curated set of reusable skills and project instructions for coding agents. Each skill spells out what to inspect, what to do, and how to verify the result.

## 30-second quickstart

```bash
git clone https://github.com/metraflaxtech-png/agent-toolbelt.git
cd agent-toolbelt
python3 scripts/validate_skills.py --refresh
```

Start with the [code review skill](skills/code-review/SKILL.md) or [project instruction snippets](snippets/AGENTS.md). First PR? Pick an [open starter issue](https://github.com/metraflaxtech-png/agent-toolbelt/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22+no%3Aassignee).

## Why this exists

Coding agents are only as good as the instructions they follow. Out of the box they review code superficially, write tests that assert nothing, and produce vague commit messages. A good `SKILL.md` turns a vague request ("review this") into a repeatable procedure: gather context, check specific things, report in a fixed format, verify.

This repo is a small, curated, community-maintained set of those procedures. Every skill is:

- **Concrete**: ordered steps with real commands, not platitudes.
- **Verifiable**: ends with a check or a defined output format.
- **Agent-neutral**: the same content ships as a skill file (`SKILL.md`) and a generated rule (`rule.mdc`).
- **Validated**: CI checks every skill's frontmatter and that the generated rule is in sync.

## Install

Clone once:

```bash
git clone https://github.com/metraflaxtech-png/agent-toolbelt.git
cd agent-toolbelt
```

To see the supported targets and options without installing anything, run
`./scripts/install.sh --help`.

Passing a target without skill names installs **all** skills for that target.
Running `./scripts/install.sh` without a target instead prints usage to stderr
and exits with status 2. It does not install anything.

### Preview an install

Run the same install command with `--dry-run` before applying it:

```bash
./scripts/install.sh cursor code-review write-tests commit-message --dry-run
./scripts/install.sh claude --project code-review --dry-run
```

The preview shows `CREATE` for a missing managed file, `UNCHANGED` for a
byte-identical file, `REPLACE` for an edited file, and `BLOCKED` for a path
the installer cannot use. Neither file contents nor local edits appear in
the output. A blocked selection exits with status 1; a successful preview
creates no files or directories. Existing files outside the selected
managed paths are never part of the plan.

Remove `--dry-run` to apply the plan. Changed files are still replaced;
back up your edits if you want to keep them. The installer checks the
whole selection before its first write. The preview is not a transaction
or a guarantee against concurrent changes or later I/O failures.

To reproduce the banner from the root of a clone:

```bash
installer="$PWD/scripts/install.sh"
(
  cd "$(mktemp -d)"
  "$installer" cursor code-review write-tests >/dev/null
  printf '\nLocal review note.\n' >> .cursor/rules/code-review.mdc
  "$installer" cursor code-review write-tests commit-message --dry-run
)
```

### Install skill files

```bash
# all skills, for every project (~/.claude/skills)
./scripts/install.sh claude

# only some skills
./scripts/install.sh claude code-review write-tests

# just for the current project (./.claude/skills)
./scripts/install.sh claude --project
```

Or copy a folder by hand: `cp -r skills/code-review ~/.claude/skills/`. Agents can pick a skill by its `description`, or you can ask for it by name ("use the code-review skill on my staged changes").

### Install project rules

Run this inside your project:

```bash
/path/to/agent-toolbelt/scripts/install.sh cursor            # all rules
/path/to/agent-toolbelt/scripts/install.sh cursor commit-message
```

This copies `rule.mdc` files into `.cursor/rules/`. They are "agent requested" rules: The editor attaches one when its description matches your request, or you can `@`-mention it.

### Use project instructions

Paste the body of a `SKILL.md` into your `AGENTS.md`, or start from [`snippets/AGENTS.md`](snippets/AGENTS.md) for ready-made project-instructions blocks.

## Skills

| Skill | What it does |
|---|---|
| [`accessibility-audit`](skills/accessibility-audit/SKILL.md) | Audit a web UI change for common WCAG 2.2 issues and report findings by criterion with fixes. |
| [`add-logging-and-observability`](skills/add-logging-and-observability/SKILL.md) | Add useful structured logs, metrics and traces without noise or sensitive-data leaks. |
| [`api-design-review`](skills/api-design-review/SKILL.md) | Review REST or GraphQL API changes for compatibility, security boundaries and client usability. |
| [`changelog-entry`](skills/changelog-entry/SKILL.md) | Write user-facing changelog entries in Keep a Changelog format from commits or a diff. |
| [`code-review`](skills/code-review/SKILL.md) | Review a diff or set of changed files for correctness, risk and maintainability, and report findings ranked by severity. |
| [`commit-message`](skills/commit-message/SKILL.md) | Write a clear Conventional Commits message from the staged changes. |
| [`dependency-upgrade`](skills/dependency-upgrade/SKILL.md) | Upgrade a project's dependency (or all outdated ones) safely by reading changelogs, bumping in small batches, and verifying with tests. |
| [`dockerfile-review`](skills/dockerfile-review/SKILL.md) | Review container builds for security, reproducibility, image size and runtime reliability. |
| [`error-handling-review`](skills/error-handling-review/SKILL.md) | Review failure paths, swallowed errors, retries, timeouts and cleanup behavior. |
| [`explain-codebase`](skills/explain-codebase/SKILL.md) | Build a quick, accurate mental map of an unfamiliar repository (purpose, structure, entry points, data flow, how to run and test). |
| [`feature-flag-review`](skills/feature-flag-review/SKILL.md) | Review a feature flag or experiment change for safe defaults, off-path behavior, rollout observability, and cleanup. |
| [`flaky-test-investigation`](skills/flaky-test-investigation/SKILL.md) | Investigate and fix intermittent or flaky tests using repeatable reproduction, root-cause isolation, and multi-run verification. |
| [`json-output-compatibility`](skills/json-output-compatibility/SKILL.md) | Review CLI or API JSON output changes for script compatibility, checking removed fields, type changes, and absent-vs-null keys. |
| [`performance-profiling`](skills/performance-profiling/SKILL.md) | Find and fix a real performance bottleneck by measuring a baseline, profiling the hot path, changing one thing, and re-measuring. |
| [`pr-description`](skills/pr-description/SKILL.md) | Generate a pull request title and description from the branch's commits and diff. |
| [`safe-refactor`](skills/safe-refactor/SKILL.md) | Restructure code without changing behavior, in small verified steps. |
| [`security-check`](skills/security-check/SKILL.md) | Audit code or a diff for common security vulnerabilities (injection, authz gaps, secrets, unsafe deserialization, SSRF, path traversal) and report exploitable issues with fixes. |
| [`sql-migration-review`](skills/sql-migration-review/SKILL.md) | Review a database schema migration for data loss, locking, rollback and compatibility problems before it runs in production. |
| [`systematic-debugging`](skills/systematic-debugging/SKILL.md) | Find the root cause of a bug using a reproduce-isolate-hypothesize-verify loop instead of guessing. |
| [`write-docs`](skills/write-docs/SKILL.md) | Write or improve developer documentation (README, how-to, API reference, docstrings) that is accurate and verified against the code. |
| [`write-tests`](skills/write-tests/SKILL.md) | Write focused, maintainable unit tests for existing code using the project's own test framework and conventions. |

Each skill folder contains:

```
skills/<name>/
  SKILL.md    # Skill file (source of truth)
  rule.mdc    # Rule, generated from SKILL.md
```

## Contributing

Contributions are what make this useful, and the easiest first PR is one new skill (about 15 minutes).

1. Pick an idea from the [good first issues](https://github.com/metraflaxtech-png/agent-toolbelt/labels/good%20first%20issue) or propose your own.
2. Follow the template in [CONTRIBUTING.md](CONTRIBUTING.md).
3. Run `python3 scripts/validate_skills.py --refresh`.
4. Open a PR. CI runs the same checks.

Questions or ideas? Start a [discussion](https://github.com/metraflaxtech-png/agent-toolbelt/discussions). Please follow the [Code of Conduct](CODE_OF_CONDUCT.md).

## License

[MIT](LICENSE) © 2026 Sangram More

## More from metraflaxtech-png

- [llm-output-extract](https://github.com/metraflaxtech-png/llm-output-extract): extract and validate structured output from LLM replies (Markdown fences, broken JSON, XML/tool-call tags, JSON Schema checks)
- [mcp-server-test-runner](https://github.com/metraflaxtech-png/mcp-server-test-runner): MCP server that lets AI coding agents run your tests (pytest, go test, cargo, Jest, Vitest) and get structured failures
- [prompttest](https://github.com/metraflaxtech-png/prompttest): regression-test LLM prompts with YAML suites in CI
- [mcp-server-repo-context](https://github.com/metraflaxtech-png/mcp-server-repo-context): MCP server giving coding agents token-budgeted repo context
- [agents-md-sync](https://github.com/metraflaxtech-png/agents-md-sync): sync project instructions from one source
- [mcp-server-docs-search](https://github.com/metraflaxtech-png/mcp-server-docs-search): MCP server that lets AI agents search your local Markdown docs
- [llm-tool-schema-lint](https://github.com/metraflaxtech-png/llm-tool-schema-lint): lint LLM function-calling and MCP tool schemas before your model sees them
- [mcp-server-git-history](https://github.com/metraflaxtech-png/mcp-server-git-history): MCP server giving AI coding agents read-only git history (blame, line history, churn)

## Contributors

Thanks to everyone who has had a pull request merged.

- [@2k5shubham](https://github.com/2k5shubham)
- [@AAD0098](https://github.com/AAD0098)
- [@Aaryanvyas](https://github.com/Aaryanvyas)
- [@akshaytheflash](https://github.com/akshaytheflash)
- [@AnkitPandit120](https://github.com/AnkitPandit120)
- [@Ash1-gif](https://github.com/Ash1-gif)
- [@ashishdhillon](https://github.com/ashishdhillon)
- [@AyushPaul26](https://github.com/AyushPaul26)
- [@Brilliancoder](https://github.com/Brilliancoder)
- [@DAONLYGREATMAN](https://github.com/DAONLYGREATMAN)
- [@exitliqllm](https://github.com/exitliqllm)
- [@Ganeshredd](https://github.com/Ganeshredd)
- [@HarshavardhanreddyR](https://github.com/HarshavardhanreddyR)
- [@ImagineNotChetng](https://github.com/ImagineNotChetng)
- [@limeefun](https://github.com/limeefun)
- [@loaff123](https://github.com/loaff123)
- [@Mr-Neutr0n](https://github.com/Mr-Neutr0n)
- [@musaaak](https://github.com/musaaak)
- [@respawnsaad](https://github.com/respawnsaad)
- [@s1reyash](https://github.com/s1reyash)
- [@SatriaBagusNurhadianto](https://github.com/SatriaBagusNurhadianto)
- [@Shanky085](https://github.com/Shanky085)
- [@vashisht-k](https://github.com/vashisht-k)
- [@VENKATESH7569](https://github.com/VENKATESH7569)
