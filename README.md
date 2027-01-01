# Robe Engineering Capability Catalog

<p align="center">
  <img src=".github/assets/brand-banner.svg" alt="Robe Engineer - engineering enablement resources and practices" width="100%" />
</p>

<p align="center">
  <img src=".github/assets/brand-icon.svg" alt="" width="34" height="34" />
  <strong>Engineering Enablement</strong>
</p>

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![PR CI](https://github.com/robe-land/robe-engineer/actions/workflows/verify.yml/badge.svg?event=pull_request)](https://github.com/robe-land/robe-engineer/actions/workflows/verify.yml)
[![Declared Python requirement](https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2Frobe-land%2Frobe-engineer%2Fdevelop%2F.github%2Fbadges%2Fpython.json)](pyproject.toml)
[![Top language](https://img.shields.io/github/languages/top/robe-land/robe-engineer)](https://github.com/robe-land/robe-engineer)
[![Language count](https://img.shields.io/github/languages/count/robe-land/robe-engineer)](https://github.com/robe-land/robe-engineer)
[![Last commit](https://img.shields.io/github/last-commit/robe-land/robe-engineer/develop)](https://github.com/robe-land/robe-engineer/commits/develop)
[![Python](https://img.shields.io/badge/Python-3.11%2B-64748B)](pyproject.toml)
[![Copilot resources](https://img.shields.io/badge/Copilot-Agents%20and%20Skills-64748B)](catalog.json)

A personal inventory of reusable Copilot skills, agents, and
instructions. The catalog describes capabilities; it does not install them,
grant permissions, or replace their owning instructions.

**Explore:** [Catalog](#contents) · [Robe Land architecture collection](docs/architecture/README.md) · [Resource lifecycle](#lifecycle) · [Engineering lifecycle CLI](#engineering-lifecycle-cli) · [Engineering decisions](docs/decisions/)

**Code and tests:** [Lifecycle CLI](src/eng_lifecycle/) · [Test suite](tests/)

> Maintained by [Robe Land](https://github.com/robe-land).
>
> Original work is licensed under [LICENSE](LICENSE). Third-party
> materials retain their applicable licenses and copyright notices; see
> the notices accompanying those materials and the repository's
> third-party attribution index, where applicable.

**Related repositories:** [Organization resources](https://github.com/robe-land/robe-land-org-config) · [Event platform](https://github.com/robe-land/robe-platform-event) · [Robe Land branding](https://github.com/robe-land/.github/tree/main/branding)

## Contents

- [catalog.json](catalog.json): machine-readable inventory.
- [evaluations/](evaluations/): focused reviews and outstanding decisions.
- [agents/sources/](agents/sources/): original and archived agent material, kept outside Copilot discovery paths.
- [agents/adopted/](agents/adopted/): canonical sources for approved agent implementations.
- [skills/sources/](skills/sources/): candidate skill sources with recorded provenance.
- [skills/adopted/](skills/adopted/): canonical sources for approved reusable skills.
- [docs/decisions/](docs/decisions/): shared engineering decisions.
- [docs/assessments/](docs/assessments/): dated engineering assessments and performance baselines.
- [docs/standards/](docs/standards/): reusable engineering and UX standards.
- [Engineering observability](docs/standards/engineering-observability.md):
  portable evidence and continuous-improvement principles.
- [.github/copilot-instructions.md](.github/copilot-instructions.md): persistent repository instructions.
- [prompts/](prompts/): reusable prompt templates.

The inventory was first captured from the local machine on 2026-11-21 and
reorganized on 2026-11-23. Paths beginning `~/` are observed locations on
that machine, not promises that a capability is installed or loaded
elsewhere. Repository revision values refer to the last commit observed for
that file; provider-managed cache names are not upstream versions. `null`
means unknown or not verified.

## Robe Land ecosystem architecture

The [architecture collection](docs/architecture/README.md) links the
ecosystem overview and focused views of event flow, email retrieval,
development infrastructure, the intended GCP target, and engineering
enablement. Its diagrams distinguish documented local implementations from
accepted direction and future work. They complement the accepted
[organizational taxonomy](docs/decisions/organizational-architecture-and-repository-taxonomy.md)
and do not prescribe separate repositories or deployments.

![Robe Land ecosystem architecture](docs/architecture/robe-land-ecosystem.svg)

`catalog.json` is the authoritative inventory for agents and skills. It
records evaluation status, provenance, source revision or its unknown state,
and current and original locations. Evaluation documents provide supporting
evidence. Candidate files under `agents/sources/` are not approved or
activated; only deliberately installed approved implementations are used.
Repository-scoped skills remain in their owning repositories and are
referenced here rather than copied.

The ADR Generator's committed Engineering original and archived Platform
candidate are kept separately under `agents/sources/`; the adopted portable
implementation remains under `agents/adopted/`. The catalog and evaluation
record their verified content relationships without asserting a derivation
between the two originals. The adopted
[Specification Authoring skill](skills/adopted/specification-authoring/SKILL.md)
and optional template provide reusable documentation guidance; the skill's
provenance and evaluation are recorded in
[evaluations/specification-authoring.md](evaluations/specification-authoring.md).
The adopted [Relational Database Design skill](skills/adopted/relational-database-design/SKILL.md),
its [accepted ADR](docs/decisions/relational-database-design.md), and
[model templates](skills/adopted/relational-database-design/templates/)
provide reusable relational-modeling guidance while keeping runtime
persistence owned by each service or consumer.
The [Principal Software Engineer](agents/adopted/principal-software-engineer.agent.md)
and [Software Engineer](agents/adopted/software-engineer.agent.md) agents
separate technical leadership and design evaluation from scoped
implementation. Their reusable review, testing, and debt-assessment methods
are in the [adopted skills](skills/adopted/README.md). Their source
disposition is recorded in
[evaluations/software-engineering-resources.md](evaluations/software-engineering-resources.md).
The decisions directory contains accepted architecture and lifecycle
records. Adoption, publication, and local installation are distinct
activities, recorded in the catalog and evaluation documents.

## Lifecycle

1. **Discover:** record name, type, source and license if known, revision,
   intended scope, observed location, and overlap. Do not execute or install
   an unreviewed capability.
2. **Evaluate:** inspect its instructions and any scripts, permissions,
   dependencies, and applicable license; compare project conventions and
   existing capabilities. Record risks and evidence in `evaluations/`.
3. **Adopt:** confirm the intended scope and supported harness location;
   verify discovery and behavior in a fresh session. Record the approved
   source revision, customization, installation location, and review date.
   Catalog status alone does not install or activate anything.
4. **Update:** compare upstream changes against the recorded revision and
   local customizations, review safety and compatibility, then verify again.
5. **Retire:** record why and when a capability was retired. Remove or disable
   an installation only with appropriate authorization; retain the catalog
   history and provenance.

Statuses are `discovered`, `evaluating`, `adopted`, and `retired`. They
describe review status, not proof of activation. Never store credentials,
tokens, private runtime data, or sensitive payloads in the catalog.

## Scope and ownership

- Personal Copilot skills and agents can be maintained here and installed in
  harness-supported user locations after review. A specifically authorized
  trial installation may remain under `evaluating`; candidate files are not
  installed or adopted merely by being present.
- Project-specific instructions and skills remain authoritative in their
  owning repositories. Their records here are references, not copies.
- Provider-managed runtime and plugin capabilities remain managed by their
  providers. Cache paths are observations, not stable installation APIs.
- Avoid duplicating an existing capability under the same name across scopes
  unless activation and precedence have been reviewed in the target harness.

The [ADR Generator evaluation](evaluations/adr-generator.md) documents a
proposed personal placement and its conflicts with repository conventions.
The [provider capabilities evaluation](evaluations/provider-capabilities.md)
records discovery and provenance limits.

## Engineering lifecycle CLI setup

The CLI requires Python 3.11 or newer. From the repository root, create a
local virtual environment and install the package in editable mode:

```sh
python3 -m venv .venv
```

Activate it in each development terminal before using the CLI. For Bash or
other POSIX-compatible shells:

```sh
. .venv/bin/activate
```

For Fish:

```fish
source .venv/bin/activate.fish
```

With the environment activated, install the CLI using its `python` and check
that its executable is on `PATH`:

```sh
python -m pip install -e .
eng-lifecycle --help
```

Activation affects only the current shell and its child processes. For a new
terminal, activate the same environment again; from another repository, use
the activation script in this repository's `.venv` by its path.

Alternatively, if `~/.local/bin` is on `PATH`, expose the installed command
to new terminals without activation. From this repository's root:

```sh
mkdir -p "$HOME/.local/bin"
ln -s "$PWD/.venv/bin/eng-lifecycle" "$HOME/.local/bin/eng-lifecycle"
```

The link points to this checkout and its virtual environment; keep both in
place. Do not replace an existing command without reviewing it. Verify
`eng-lifecycle --help` in a new terminal. If the command is not found,
complete the setup rather than using a session-specific executable path.

## Engineering lifecycle CLI

The local, dependency-light lifecycle CLI manages generated feature branches,
workspace handoffs, candidate readiness and approval, focused verification,
read-only GitHub observations, and post-approval integration.

### Command reference

This reference describes `develop`'s current parser in
[`src/eng_lifecycle/cli.py`](src/eng_lifecycle/cli.py#L1711). The parser is the
source of accepted command names and arguments; there are no nested
subcommands. All commands accept optional `--repo PATH`, defaulting to `.`.
Repeatable options are marked below. Run `eng-lifecycle --help` or
`eng-lifecycle COMMAND --help` for the installed CLI's help.

**Version scope:** consumers pinned to another revision must use that
revision's parser and `--help`; older pins do not include every command
described here. The repository's current `main` branch is a catalog landing
branch and does not contain the CLI; the governed CLI source and this reference
are on `develop`.

`--feature` means the exact feature branch and must match the checked-out
branch, except for read-only `execution-status` and `resume`'s documented
post-integration recovery path.
`--criteria` and `--criteria-file` are mutually exclusive and required on
`review`, `architecture-review`, `approve`, `status`, `integrate`, and
`resume`. Options shown as `...` may be repeated.

| Command and supported arguments | Purpose, prerequisites, and side effects |
| --- | --- |
| `start [--repo PATH]` | Requires no Git operation in progress and a clean checkout of the configured base, or a clean generated local-only working branch. From the base, fetches and fast-forwards it, then creates a local-only `feature/next-<uuid>` branch (using the configured prefix); on that generated branch, verifies it remains local-only and reuses it. Changes local Git refs/checkout, but creates no lifecycle record. |
| `continue --feature BRANCH [--repo PATH]` | Requires the named feature branch to be checked out. Reports current changes, latest checkpoint, and whether ownership still covers the audited workspace; does not stage or modify source. |
| `execution-status --feature BRANCH [--repo PATH]` | Read-only report of unfinished instrumented invocations for the exact feature branch, including during an unfinished Git operation. Does not retry, stop, or modify an invocation. |
| `checkpoint --feature BRANCH [--repo PATH] [--completed TEXT ...] [--remaining TEXT ...] [--blocker TEXT ...] --next-action TEXT [--path-disposition JSON ...]` | Requires the named feature branch, a complete workspace-audit scope, and a task owner/disposition for every changed or predeclared output path. Saves a new checkpoint and refreshes an audit; does not stage or modify source. |
| `commit --message TEXT --path PATH ... [--authorize CATEGORY ...] [--repo PATH]` | Requires a feature branch, at least one path, a valid checkpoint/handoff, no pre-populated index, and `include` ownership for all committed paths. Runs configured formatting on requested paths before staging and prepares staged metadata outputs. Candidate-policy commit checks run fail-fast in an isolated temporary detached worktree materialized from the staged tree; Git commit hooks also run there, and any hook-induced tree change is rejected. The verification worktree is normally removed after success or failure; if cleanup fails, its registered directory is preserved and the recovery path is reported. The feature ref advances only to the exact verified commit. Unrelated tracked and untracked worktree files remain untouched and are not visible to checks. A failed check or snapshot mutation creates no candidate and restores only the initially clean index, leaving worktree files available for retry. Success records check and hook outcomes in `commit.json`. **The parser has no `--feature` option; it uses the current branch.** |
| `review --feature BRANCH (--criteria TEXT \| --criteria-file FILE) [--authorize CATEGORY ...] [--repo PATH]` | Requires the matching checked-out feature, a clean committed candidate, valid handoff, and configured readiness checks. Runs readiness checks and applicable visual verification; replaces the current readiness evidence and review records. |
| `architecture-review --feature BRANCH (--criteria TEXT \| --criteria-file FILE) --decision {accepted,changes-requested} --reviewer TEXT --evidence TEXT [--repo PATH]` | Requires the matching clean candidate and successful readiness evidence for the same criteria and policy. Records/replaces the architectural decision; only `accepted` can proceed to approval. |
| `approve --feature BRANCH --message TEXT (--criteria TEXT \| --criteria-file FILE) [--repo PATH]` | Requires the exact message `APPROVED`, a clean matching candidate, valid readiness and accepted architectural review, and valid handoff. Replaces the candidate-bound approval record. The CLI checks the literal; the required user approval must still be obtained separately. |
| `status --feature BRANCH (--criteria TEXT \| --criteria-file FILE) [--repo PATH]` | Requires the feature branch to be checked out and criteria supplied. Validates the current approval against the current candidate, policy, evidence, and handoff; reports current validity, not historical status. |
| `integrate --feature BRANCH (--criteria TEXT \| --criteria-file FILE) [--authorize CATEGORY ...] [--repo PATH]` | Requires exact approval and valid readiness, architecture, policy, and handoff evidence. Performs configured checks and authorized remote integration operations, including push/PR, required CI/review checks, merge, and cleanup. |
| `resume --feature BRANCH (--criteria TEXT \| --criteria-file FILE) [--authorize CATEGORY ...] [--repo PATH]` | Requires the same approved candidate and integration identity. Recovers an interrupted integration from Git, GitHub, and local integration state; from the base/generated working branch it also validates the source checkpoint and workspace audit. May continue remote/local integration operations; it is not general history retrieval. |
| `verify-focused --feature BRANCH [--authorize CATEGORY ...] [--repo PATH]` | Requires the matching feature branch and configured focused checks. Runs the checks, fingerprints configured inputs and Git state before/after, and writes a diagnostic receipt. It does not confer readiness or approval. |
| `project-reconcile --owner LOGIN --number NUMBER [--repo PATH]` | Requires valid project coordinates, a usable repository origin, and GitHub API access. Reads and paginates the organization Project, prints the snapshot/reconciliation result, and does not persist it or mutate GitHub. |
| `workspace-audit --workspace PATH ... [--repo PATH]` | Requires at least one accessible Git repository path. Reads linked worktree identities/status and locally known upstream divergence, writes a unique audit snapshot under the coordinator's Git metadata, and does not fetch or modify source. |
| `verify-protection [--repo PATH]` | Requires a configured origin/policy and GitHub access. Reads branch-protection state and prints a report; does not change protection or persist a report. |

Typical setup and handoff syntax:

```sh
eng-lifecycle start --repo .
eng-lifecycle workspace-audit --repo . --workspace "$PWD"
eng-lifecycle checkpoint --repo . --feature <branch> \
  --completed "Implemented validation" \
  --remaining "Add malformed-input coverage" \
  --path-disposition '{"worktree":"/path/to/repository","path":"src/module.py","task":"issue-or-task-id","disposition":"include","reason":"Part of this increment"}' \
  --next-action "Add the malformed-input test"
eng-lifecycle commit --repo . --message "Implement validation" --path src/module.py
```

When configured, `formatting_gate.commands` receive the requested commit paths
as trailing arguments and run before staging. The formatter is selected from
the lifecycle configuration in the candidate (the current `HEAD` configuration
unless `.github/lifecycle.json` is itself in the requested paths), not from
uncommitted worktree-only policy changes. For example, install the pinned
formatter used by this repository with
`.venv/bin/python -m pip install -e ".[dev]"`.
The lifecycle CLI rejects requested paths containing symbolic links before
invoking any configured formatter to keep formatting within the declared
commit scope.
Commit-gate commands execute from the temporary staged-candidate worktree and
should make their toolchain dependencies available independently of ignored
files in the active checkout.

The command reference above describes the approval and integration commands,
including their prerequisites and effects. It does not provide an end-to-end
approval transcript. The command reference and operational descriptions are
cross-linked from
[Copilot instructions](.github/copilot-instructions.md#lifecycle-command-map)
so both engineers and agents can discover them.

### Consumer adoption

Repositories adopt the shared lifecycle CLI by pinning a reviewed,
immutable commit from this repository and installing that same version for
candidate preparation and CI. Each consumer owns its `.github/lifecycle.json`,
readiness and integration checks, branch-protection configuration, and
authorization policy. The [Robe Platform Event lifecycle
skill](https://github.com/robe-land/robe-platform-event/blob/develop/.github/skills/feature-lifecycle/SKILL.md)
demonstrates this pattern: it invokes the shared CLI, while the repository
pins the CLI in its own
[metadata requirements](https://github.com/robe-land/robe-platform-event/blob/develop/.github/requirements-metadata.txt)
and maintains its own
[lifecycle policy](https://github.com/robe-land/robe-platform-event/blob/develop/.github/lifecycle.json).

The catalog also records a separate, repository-specific feature-lifecycle
skill for [Mailflow](https://github.com/robe-land/mailflow). Updates here do
not silently replace consumer instructions or change their policy. A
consumer choosing to adopt a new CLI version reviews and pins it through its
own lifecycle; its local skill and policy remain under that repository's
ownership.

Reusable agent and skill content follows a separate path: publication
requires explicit approval and a new resource-qualified tag in
[`robe-land/.github`](docs/decisions/shared-resource-publication.md).
Consumers install the approved resource from that exact tag using the
supported mechanism. A change to this repository's instructions or CLI does
not itself publish or install an agent or skill.

Run the required local checks from the repository root:

```sh
./scripts/verify
```

The entry point compiles the Python sources and runs the unit suite. The
lifecycle commit and readiness gates invoke it; verification alone does not
record approval or authorize integration.

### Engineering evidence preservation

Repositories may opt in with `"observability": {"enabled": true}` in
`.github/lifecycle.json`. Before and after instrumented lifecycle operations,
the CLI attempts to preserve allowlisted lifecycle metadata, including failed
operations and unfinished execution records. Collection is separate from the
lifecycle outcome: warnings identify missing or incomplete collection, and a
collector failure does not alter verification or approval.

The local store is `$XDG_STATE_HOME/eng-lifecycle/observability`, or
`~/.local/state/eng-lifecycle/observability` when `XDG_STATE_HOME` is unset.
The store directories must be owner-controlled and private; files are
owner-only. Records are append-oriented and include collection time, source
identity, version, and a hash of the local repository path. Source corrections
are retained as separate versions. Evidence is not encrypted, uploaded,
automatically deleted, or backed up. The owner is responsible for a protected
backup, restoration, and an appropriate retention/deletion policy. Loss of the
machine without a backup remains a loss of evidence.

Session capture is optional. Set `ENG_OBSERVABILITY_SESSION_ID` to select a
specific session, or explicitly opt in to scanning local sessions by setting
`"scan_local_sessions": true` alongside `"enabled": true` and setting the
user-controlled `ENG_OBSERVABILITY_SCAN_LOCAL_SESSIONS=1` environment variable.
The latter performs a best-effort scan of owner-controlled local session
directories, including sessions unrelated to the repository; obtain the user's
approval before enabling it. Each discovery attempt examines at most 128
directory entries, after lifecycle evidence collection. A bound-hit warning
means historical session coverage is incomplete; this scan does not guarantee
discovery of every pre-existing session directory. Portable directory
enumeration has no durable cross-process continuation position, so repeated
scans can revisit the same prefix; later entries may never be discovered. Treat
this as best-effort sampling, not an exhaustive or fair historical index, and
do not infer completeness from a successful scan. Discovered sessions are not
associated with a repository or Work Item. Explicit environment associations
are retained as unverified, including when scanning is enabled; they do not
establish Work Item ownership. The best-effort Copilot adapter reads local
`events.jsonl`; it is
not a supported provider contract. Active, interrupted, malformed, rotated,
inaccessible, or unsupported sources can be incomplete. Subsequent lifecycle
invocations resume collection from a cursor; repeated events are not duplicated.
The adapter records permitted usage, tool and agent metadata, explicit skill
names, and hashes of recognized knowledge-file paths, not prompts, source
contents, command arguments, or tool outputs. Usage identifiers are hashed
before preservation to support deduplication without storing their full values.
Path hashes and identifiers can themselves be sensitive. Agent, skill and file
observations do not prove application, conformance, or effectiveness.

For the Copilot harness, an optional session hook can enqueue collection when a
session starts, resumes, or ends, independently of lifecycle commands. Set
`ENG_OBSERVABILITY_SESSION_HOOK=1` in the host environment and install this
configuration as `.github/hooks/observability.json` only in a trusted, opted-in
repository, substituting the path to its installed Python environment:

```json
{
  "version": 1,
  "hooks": {
    "SessionStart": [
      {"type": "command", "command": "./.venv/bin/python -m eng_lifecycle.copilot_hook", "timeoutSec": 2}
    ],
    "SessionEnd": [
      {"type": "command", "command": "./.venv/bin/python -m eng_lifecycle.copilot_hook", "timeoutSec": 2}
    ]
  }
}
```

The adapter retains only the hook's session ID, timestamp, event, and
documented start/end reason; prompts and messages are not retained. The
reported working directory identifies the host's repository context, not a
Work Item or necessarily the repository being changed. Hook-reported
associations are unverified. Support is harness-dependent and must be tested
in a new session; it is not established by this configuration alone. Hooks
cannot guarantee final collection after an abrupt host crash or without a later
eligible session. A queued hook request requires the opt-in still present in
the environment of the worker processing it.

Each boundary submits a durable local request and starts an on-demand worker
when needed. Collection can continue after the lifecycle command returns.
Each worker handles at most four requests and inspects at most 128 queue entries
per request lookup. New requests and failed-request retries use separate
directories and are selected in alternating order. Failed retries move to a
next-generation queue and are promoted after the current retry queue is
exhausted, so a persistent failing prefix cannot indefinitely block later
retries. A worker exits with any remaining backlog, which a later boundary
resumes.
Each collection has a two-second budget, processes lifecycle sources through a
rotating 16-shard cursor with per-source version markers, and preserves
incomplete status for later collection.
Opted-in local-session scanning advances one resumable session slice per
discovered session. Pending requests include local repository paths and are
protected in the private store. The worker can use local CPU and I/O while it
drains work. A failure or source problem is reported as incomplete and never
substitutes for the lifecycle's own evidence.
Before retrying a scan, the worker rechecks the repository setting and the
user opt-in inherited at worker launch; removing either prevents a later worker
from running an earlier queued scan. Repository permission is also rechecked
between session chunks. Environment changes do not propagate to an already-running
process; disable the repository setting to stop its subsequent scan chunks.
`eng-lifecycle observability-summary --repo .` summarizes the local store across
repositories, pending requests, worker diagnostics, and ambiguous revisions.
Unexpected worker errors are written to the private `worker.log`. Token
counters can overlap, provider units and actual billing are not reconciled,
and completeness is not guaranteed. The portable methodology is documented in
the [Engineering observability standard](docs/standards/engineering-observability.md).

### Product visual verification

Product repositories may configure `visual_verification_gate` in
`.github/lifecycle.json`. Its policy must already exist on the configured base
branch before UI work starts. A readiness review automatically runs its single
structured-result command when a changed path matches `ui_paths`; common UI
file types and directories also cause review to fail if no base policy covers
them. This is a readiness control, not a separate command an agent can elect to
skip.

The product owns its Storybook stories and components, application routes,
fixtures, design tokens, fonts, Playwright tests, and versioned screenshot
baselines. The shared lifecycle validates the product's report and evidence; it
does not implement screenshot comparison. Use Playwright Test's screenshot
assertions (for example, `toHaveScreenshot`) rather than a custom comparator.
Configure exact browser/version, viewport, locale, timezone, color scheme,
device scale, reduced motion, fixture set, and font files. Fingerprint the
Playwright configuration and all fixture/font inputs in `configuration_paths`.
Declare required scenarios with route, identity, business state, and their
baseline path. The JSON result must bind those scenarios to the candidate,
baseline manifest, configuration fingerprint, screenshot comparison, and
assertions for clipping, overflow, and required-element visibility.

The baseline manifest uses schema 1 with a version and a map of repository-
relative baseline paths to SHA-256 checksums. UI candidates compare only with
the manifest and image files already present on the configured base commit;
they cannot update baselines in the same candidate. A baseline-only candidate
must version and checksum its baseline changes, pass the existing readiness
checks, and receive the normal explicit owner approval. That approval binds
the candidate and manifest hash; subsequent visual evidence identifies the
accepted base commit and exact manifest hash. This prevents regenerating a
baseline inside a failing UI candidate from converting it into a pass.

The lifecycle does not automatically invoke every transition: callers still
invoke checkpoint, commit, review, architectural review, approval, and
integration operations. Once `review` is invoked, applicable visual checks
run automatically, and approval/integration validate the candidate-bound
result. Integration continues to orchestrate its existing post-approval
checks.

### Opt-in repository metadata

Repositories may opt in to deterministic badge metadata with
`.github/repository-metadata.json`. Schema 1 currently supports the
`python-requires` adapter: `source` names a repository-relative PEP 621
manifest and `output` names a distinct repository-relative Shields endpoint
JSON file. See this repository's
[configuration](.github/repository-metadata.json) and
[generated output](.github/badges/python.json). The badge displays the
complete `project.requires-python` declaration, not a tested-version claim.
Unknown adapters and invalid or unsafe paths are rejected.

Pin the shared CLI to a reviewed, immutable Engineering commit when adopting
it in another repository, including in CI. Install that same pinned version
for lifecycle candidate preparation and metadata checks; do not rely on an
unpinned checkout or a floating package version. Each repository owns its
configuration, badge URL, check wiring, and decision to adopt.

`eng-lifecycle commit` generates configured outputs from the **staged**
configuration and source files after staging the requested paths. It adds
those outputs to the candidate before commit checks. Unstaged source changes
are not included. It refuses to overwrite a modified output that differs
from both the committed and generated contents. Commit the configuration and
its input paths together when first opting in. If preparation fails after
staging, inspect the index and resolve the problem without discarding changes.

For manual preparation, `eng-metadata generate --repo .` uses working-tree
inputs and applies the same overwrite protection; it does not stage files.
`eng-metadata check --repo .` only checks for drift and never regenerates.
Configure that check in the repository's existing readiness and CI commands.
This repository runs it in `./scripts/verify`; neither check reruns tests.
Generate before committing and before candidate review or approval; never
rewrite approved candidates as part of verification or integration.

The endpoint badge reads the generated file from the configured public
branch through Shields.io; its display may be cached and does not describe
unmerged changes. Private repositories need an endpoint accessible to the
badge service or should omit that badge. Test-result and coverage adapters
are not implemented; do not use static counts as a substitute.
The PR CI badge reports a pull-request workflow run, not necessarily
verification of the current `develop` commit.

```sh
eng-lifecycle start --repo .
eng-lifecycle commit --repo . --message "Implement increment" --path src
```

This abbreviated example assumes the workspace audit and checkpoint required
by `commit` have already been completed. `start` initiates work and prints the
generated or reused branch. For an already active feature, use `continue`
with that branch; it never creates or switches branches. Commands whose
parser accepts `--feature` require the exact branch; `commit` is the
intentional exception and reads the currently checked-out feature branch.

Install the repository pre-commit hook separately:

```sh
sh scripts/install-hooks.sh
```

The CLI stores lifecycle evidence and implementation checkpoint metadata
under Git's actual git directory. It derives branch, commit, worktree, review,
and candidate state from Git. Routine feature development uses the existing
checkout; the CLI does not create persistent feature-development worktrees.
Scoped commit verification uses an ephemeral detached worktree only to execute
checks and commit hooks against the staged candidate snapshot. It removes that
verification worktree after success or failure and does not switch or replace
the development checkout. If Git cannot remove it, the CLI preserves its
registered directory and reports the exact path and recovery command rather
than deleting it and leaving stale worktree metadata. `start` is for new work:
it reuses a clean generated local-only branch when one is checked out.
Otherwise, it requires a clean checkout of the configured base, fast-forwards
it from `origin`, and creates a collision-resistant local-only branch
automatically. It never stashes or switches directories to bypass a dirty
checkout or unrelated branch.

`continue --repo . --feature <branch>` resumes work on the existing current
feature branch, including when it tracks a remote and has uncommitted changes.
It reports the worktree changes without staging or modifying them, returns the
latest saved implementation checkpoint, and reports whether its path ownership
still covers the audited workspace. Establish that changes belong to the
active feature before editing or committing; if ownership is uncertain,
preserve the changes and ask only about that ambiguity. Use scoped commits and
do not include unrelated paths. The CLI refuses a pre-populated index. If
candidate verification or a commit hook fails, it restores that initially clean
index only when it still matches the attempted candidate tree; worktree files
remain available for correction and retry.

Save an implementation handoff on the current feature branch:

```sh
eng-lifecycle checkpoint --repo . --feature <branch> \
  --completed "Implemented the input validation" \
  --remaining "Add coverage for malformed input" \
  --blocker "Waiting for the fixture update" \
  --path-disposition '{"worktree":"/path/to/repository","path":"src/module.py","task":"robe-land/robe-engineer#48","disposition":"include","reason":"Part of this implementation increment"}' \
  --next-action "Add the malformed-input test"
```

Repeat `--completed`, `--remaining`, and `--blocker` for additional entries;
omit `--blocker` when there are no known blockers. Supply one `--path-disposition`
per changed path, with an absolute worktree path, repository-relative path,
task owner, a disposition of `include`, `preserve`, or `defer`, and a reason.
Predeclare paths produced by deterministic commit preparation when they do not
exist yet; they are still subject to the same ownership and disposition checks.
Committed paths on the feature branch must be `include`. The command refreshes
the read-only workspace audit over the roots registered by the latest
`workspace-audit` snapshot, and reuses matching dispositions from the previous
checkpoint. The first checkpoint requires a complete audit scope registered
with `workspace-audit`; this avoids silently treating the current repository as
the whole workspace. Register additional active roots with that command before
the next checkpoint. It refuses to save a handoff if the audit is incomplete or
any changed path lacks an explicit disposition.

Each checkpoint creates a uniquely identified record under that feature's
lifecycle metadata and preserves earlier checkpoints. The record includes its
timestamp, Git HEAD, working-tree state, workspace audit reference, and
per-path task ownership and disposition. `continue` presents the recorded Git
state separately from the current Git state and reports whether the path
ownership still covers the audited workspace. `commit`, `review`,
`architecture-review`, `approve`, `status`, and `integrate` refresh the audit
and reject missing, stale, or invalid handoffs before proceeding. `resume`
applies the same checks while the original feature branch is active. During
post-integration recovery from the base or generated working branch, it
requires a complete audit and valid source checkpoint; recovery verifies
branch identity and refuses to switch over changed work. The commit command
also rejects staged paths not assigned `include` for the task.

Checkpoint and audit operations do not stage or modify source files, capture
file contents, or confer readiness, acceptance, or approval. Invocation-event
coverage is limited to a defined subset of commands; see
[Execution history and retrieval](#execution-history-and-retrieval). Readiness
review still requires a clean committed candidate, so unresolved unrelated
work must be kept out of the candidate without stashing or resetting it.
`resume` remains exclusively for recovering an interrupted post-approval
integration.

The repository's `.github/lifecycle.json` defines commands as shell-like
strings or argument arrays, executed directly without a shell. Readiness
requires at least one check. For a check needing special authorization, declare
its category in `special_authorization` and use an entry such as
`{"argv": ["example-check"], "authorization": "database"}`. Supply
`--authorize database` to `review` or `commit` only after obtaining the
appropriate task-specific authorization. This flag and the repository's
classification are workflow safeguards, not permission enforcement or a
sandbox; commands can have effects beyond what their labels describe.

Integration may reuse a successful readiness result only when the readiness
gate explicitly declares a deterministic `reuse_context` in
`.github/lifecycle.json`. The declaration lists repository-relative runtime
inputs, non-secret environment variable names, the Python executable, and
distribution names whose installed files are fingerprinted. Reuse context
also fingerprints the selected Python executable, loaded Python runtime
library, and standard-library files, plus the Git executable, helper directory,
and effective Git configuration.
Missing or incomplete runtime fingerprints disable reuse. Environment values
and runtime details are hashed, not written to lifecycle evidence.
`deterministic: true` is an explicit configuration assertion: use it only for
local checks without external, time-varying, secret-dependent, or otherwise
undeclared inputs; otherwise leave reuse disabled.
Missing or legacy context, probe failures, changed inputs, or any special
authorization cause the full readiness gate to run again. Integration-gate
checks and required pull-request CI are always evaluated independently.

Readiness review requires a clean committed candidate and matching feature
name. A failed or interrupted review cannot be approved. Perform the
architectural review separately after readiness and record its outcome for the
same candidate:

```sh
eng-lifecycle architecture-review --repo . --feature <branch> \
  --criteria "Acceptance criteria" --decision accepted \
  --reviewer "Reviewer" --evidence "Review findings and disposition"
```

Run a configured focused verification operation without invoking the formal
readiness gate:

```sh
eng-lifecycle verify-focused --repo . --feature <branch>
```

Configure its commands separately as `focused_verification_gate.commands` in
`.github/lifecycle.json`. Each invocation stores a unique receipt under that
feature's Git metadata, including command output and digest, timestamps,
duration, exit status, outcome, and Git state before and after execution.
Receipts preserve history and distinguish passed checks, failed checks,
execution errors, and changes to Git state during execution. They are
diagnostic records only: they do not modify formal lifecycle evidence or
confer readiness, acceptance, or approval. The operation returns nonzero
unless every check passes and Git state remains unchanged.

Collect a complete, read-only snapshot of a GitHub organization Project and
identify mechanical reconciliation candidates:

```sh
eng-lifecycle project-reconcile --owner robe-land --number 1
```

The command paginates Project items and returns JSON containing linked issue
metadata, single-select fields, and candidate discrepancies. It never mutates
GitHub. It does not infer which issues missing from the Project should have
cards; missing-card coverage is reported as unassessed without an explicit
issue-eligibility scope. Partial GraphQL responses and incomplete pagination
are errors, not successful partial snapshots.

Collect a read-only inventory of all linked worktrees for one or more
repositories and persist the JSON evidence under the coordinator repository's
Git metadata:

```sh
eng-lifecycle workspace-audit --repo . \
  --workspace /path/to/repository-a \
  --workspace /path/to/repository-b
```

The inventory records branch and commit identity, locally known upstream and
ahead/behind counts, and staged, unstaged, untracked, and conflicted paths. It
does not fetch remotes, switch branches, modify source files, synchronize,
clean, or retire worktrees. Upstream counts use the tracking refs currently
available locally; fetch and synchronization remain separate, explicitly
authorized operations. An inaccessible worktree or a detected HEAD change
makes the snapshot incomplete and returns a nonzero exit status. The command
does not infer task ownership or dispositions for changed paths. Collection
is sequential and does not lock worktrees; `complete` means every registered
worktree was readable and its HEAD remained stable during enumeration, not
that concurrent file edits are impossible or that the snapshot is atomic.
Rerun the audit immediately before a handoff when that boundary matters.

Receipts also include before-and-after SHA-256 content fingerprints. By
default, the fingerprint scope is all tracked files and nonignored untracked
files, except paths under dependency, virtual-environment, cache, build, and
coverage directories named `.venv`, `venv`, `env`, `node_modules`, `vendor`,
`__pycache__`, `.pytest_cache`, `.mypy_cache`, `.ruff_cache`, `.tox`, `.nox`,
`.cache`, `build`, `dist`, `coverage`, and `target`. Add exact repository-
relative paths to `focused_verification_gate.fingerprint_ignored_inputs` to
include ignored verification inputs; globs, absolute paths, and paths outside
the repository are not accepted. Explicit paths override the directory
exclusions and must resolve to files inside the repository. In-repository
symlinks are fingerprinted with their link target and target-file contents;
external, dangling, or non-file symlinks fail closed.

If the initial fingerprint cannot be established, the configured checks are
not run. If fingerprinting fails after execution, the receipt records the
error and cannot report success. Matching fingerprints do not establish an
immutable execution environment and may miss transient changes that occur and
are reverted between snapshots; they also do not cover runtime dependencies,
environment state, or files outside the declared scope.

An architectural decision of `changes-requested` cannot be approved. The
architectural-review record, readiness evidence, and approval are bound to the
candidate commit and tree, acceptance criteria, and quality policy. A new
candidate therefore invalidates stale readiness, architectural-review, and
approval evidence; rerun the gates for the changed candidate. A successful
readiness rerun on the same candidate need not invalidate approval merely
because timing or other incidental evidence changed. Policy drift is reported
even when the changed policy file makes the worktree dirty; approval still
requires a clean worktree.

Architectural-review and approval records are local consistency metadata under
Git's actual git directory, not cryptographic signatures or substitutes for
configured GitHub protections.

The exact `APPROVED` message must first be given by the user in Copilot Chat
for that reviewed candidate; task authorization for implementation or
verification does not imply integration approval. Routine authorized
implementation, verification, scoped commits, and lifecycle commands do not
need repeated confirmation. Use `--authorize <category>` for a special check
only when its effects are not already authorized for the task; this flag is a
workflow safeguard, not permission enforcement or a sandbox.

### Post-approval integration

Only run `integrate` or `resume` after explicit user approval of that exact
candidate. They validate the readiness, architectural-review, and approval
evidence, run readiness and integration checks, push the approved commit, create or update its PR,
wait up to ten minutes for required CI, and check review threads and merge
eligibility. They merge only with a matching PR head, then synchronize the
local base and safely delete the merged feature branch. After cleanup, the CLI
creates a collision-resistant, local-only branch using the configured feature
prefix and a UUID4 identifier, from the synchronized base, and reports its
name; no scope or branch name is requested. `resume` reconstructs state from
Git and GitHub after interruption and reuses the same generated branch; it
uses the same approval and criteria. The next `start` reuses this branch when
it is still clean and local-only. No new source commit is created after
approval.

Each target repository must configure a nonempty `required_ci` array and an
explicit `required_review` boolean in `.github/lifecycle.json`. A true
review policy requires an approving GitHub review of the exact approved
candidate by someone other than the PR author; false permits no review but
still blocks changes requested, GitHub-required reviews, and unresolved
review threads. All named CI checks must succeed; missing, skipped, failed,
ambiguous, or pending checks never count as a pass. Checks needing separate
authorization still require the appropriate `--authorize` category. This
repository requires the `lifecycle-verify` GitHub Actions job, which runs
`./scripts/verify` on pull requests targeting `develop`; it does not add an
independent review requirement. The user's explicit candidate approval
authorizes integration but does not bypass GitHub-required reviews or other
protections. The workflow and check name still need verification in a real
pull request.

### Repository branch protection

The required protection mechanism for Robe Land's integration branches is
repository-level GitHub rulesets or classic branch protection. The baseline is
a pull request, resolved conversations, no force pushes or deletion, no
independent reviewer approvals, and no bypass actors. Require each branch's
existing applicable CI checks; do not add workflows or aggregate jobs as part
of this policy.

Each lifecycle configuration must list every existing `main`, `master`, and
`develop` branch in `branch_protection.branches`, mapping it to the CI contexts
that apply to that branch. The configured base's list must match `required_ci`.
The verifier compares this map against GitHub's paginated branch listing so
omitted and stale branch entries fail closed.
For example:

```json
{
"branch_protection": {
  "branches": {
    "develop": ["lifecycle-verify"],
    "main": []
  }
}
}
```

Run `eng-lifecycle verify-protection --repo .` during repository onboarding.
The lifecycle integration command repeats the check before pushing and before
merging. It checks all configured branches, detects conflicting classic
protections and active rulesets, and fails closed when policy or GitHub state
cannot be verified. See the
[branch protection policy](docs/decisions/branch-protection-policy.md).

GitHub Free does not support branch protection for private repositories. The
private `quick-platypus-snore` repository is an explicit enforcement exception
until the organization plan changes. A private-repository lifecycle
configuration may use
`{"branch_protection": {"exception": "github-free-private"}}`. The CLI
reports that state as an exception, never as compliant; the exception is
honored for an existing integration branch only when GitHub confirms the
repository is private and returns the specific plan restriction. If no
integration branches exist, the CLI confirms the repository is private and
reports a visible exception with an empty branch list.

The remote base must remain an ancestor of the approved candidate. Local base
divergence, changed approval bindings, conflicting PRs, and changed branch
tips block the operation. Only merge commits are supported for automatic
integration; squash and rebase are blocked before pushing. Remote cleanup
uses an expected-SHA lease, and local cleanup uses non-forced Git deletion.
GitHub branch protections are needed to close races involving base or review
changes between the final local checks and the merge request. Copilot
permissions and GitHub authentication remain separate prerequisites.
Integration uses a per-feature lock shared by worktrees; the lock is released
when the process exits, including after interruption. This implementation
requires POSIX file locking.

### Bootstrap integration

The initial integration candidate is stacked on the unmerged Increment 1
candidate. The intended first PR targets `develop` and includes both
increments, including the CI and policy configuration. Before creating that
PR, the user must explicitly approve integration of the reviewed combined
candidate; the earlier Increment 1 approval did not authorize integration.
If the base or candidate changes, produce new readiness evidence and obtain
new approval. The separate Increment 1 branch is not the combined PR's
feature branch and is not automatically cleaned up by this integration.

### Lifecycle identity and storage

The CLI has no independent lifecycle UUID. A lifecycle/work context is
identified by the resolved repository and its generated feature branch.
Subsequent commands associate with it by resolving `--repo` to a Git root and
requiring `--feature` to match the checked-out branch (with the `commit`
exception described above). The branch-derived storage directory is not a
separate work-item or candidate ID.

Other identifiers have distinct purposes:

| Identity | Meaning and use |
| --- | --- |
| Lifecycle | Repository root plus feature branch. Local feature metadata is partitioned by a short hash of that branch. |
| Work item | The caller-supplied `task` string in each checkpoint path disposition. It labels ownership; it is not validated as a GitHub issue, foreign key, or queryable index. |
| Candidate | Git commit OID and tree OID. Readiness, architectural review, and approval also bind repository, branch, base, acceptance-criteria hash, and quality-policy hash. |
| Execution | A UUID for one instrumented CLI invocation. The general event uses it as both `execution_id` and `event_id`; integration events carry it to correlate phases across invocations. |
| Integration | A 32-hex prefix of SHA-256 over the integration identity: repository name, branch, candidate commit/tree, acceptance-criteria hash, quality-policy hash, and required CI names. A change in candidate or these inputs selects a different integration identity. |

```mermaid
flowchart LR
  R["Resolved repository"] --> B["Generated feature branch"]
  B --> L["Lifecycle context<br/>repository + branch"]
  L --> H["SHA-256(branch) prefix"]
  H --> F["Git-dir/engineering-lifecycle/<branch-hash>"]
  F --> M["Mutable current-state files"]
  F --> U["Unique-ID checkpoints and receipts"]
  F --> I["Integration state and phase events"]
  R --> E["Git-dir/engineering-lifecycle-events/<execution-id>.json"]
  B --> C["Candidate<br/>commit + tree"]
  C --> A["Readiness + architecture review + approval"]
  A --> J["Integration identity<br/>candidate + criteria + policy + required CI"]
```

For each invoking worktree, `git rev-parse --absolute-git-dir` determines the
metadata root. The principal layout is:

```text
<actual-git-dir>/
├── engineering-lifecycle/
│   ├── <first-16-hex-of-sha256(branch)>/
│   │   ├── commit.json
│   │   ├── review.json
│   │   ├── evidence.json
│   │   ├── architecture-review.json
│   │   ├── approval.json
│   │   ├── integration-state.json
│   │   ├── post-integration.json
│   │   ├── checkpoints/<checkpoint-uuid>.json
│   │   ├── focused-verification/<receipt-uuid>.json
│   │   └── integration-events/<integration-id>/<event-uuid>.json
│   └── workspace-audits/<audit-uuid>.json
├── engineering-lifecycle-events/<execution-uuid>.json
└── engineering-lifecycle-running/<execution-uuid>.{json,lock}
```

`commit.json`, readiness/review/evidence, architecture-review, approval, and
integration-state/post-integration files are fixed-name current records and
can be replaced by later operations. Checkpoints, focused-verification
receipts, workspace audits, generic execution events, and integration phase
events have unique IDs and preserve prior records during normal CLI use.
Their JSON schemas are currently schema 1, except the approval record, which
is schema 2. The writer uses atomic replacement and records SHA-256 digests
where needed for consistency; unique naming is not an OS-enforced immutable
store or a cryptographic signature. There is no automatic retention,
expiration, or pruning policy, so unique-ID records accumulate until local
metadata is removed.

The record classes should not be conflated:

- **Mutable lifecycle state:** fixed-name files represent the latest commit,
  readiness, architecture review, approval, and integration progress.
- **Evidence snapshots:** each checkpoint records Git/worktree state,
  completed/remaining work, blockers, audit reference, and path ownership;
  each workspace audit snapshots registered worktrees; each focused
  verification receipt captures configured command results and before/after
  Git/content fingerprints. These unique-ID records preserve history but are
  not immutable or signed.
- **Chronological execution events:** generic command events record selected
  invocation outcomes; integration phase events separately describe steps
  such as integration start/resume, PR/CI changes, merge attempts, recovery,
  and completion. They are not a query service or a transcript of every
  subprocess.
- **In-flight execution state:** instrumented invocations record their
  coordinator process and the most recently observed check or hook process.
  A per-invocation lock distinguishes an active coordinator from an invocation
  whose completion was not recorded. The state and lock files are retained
  locally alongside completion events.

### Candidate-bound evidence and approval validity

`review` requires a clean committed candidate and stores readiness evidence
for its commit/tree, branch, configured base, criteria, quality policy,
configured checks, applicable visual result, and handoff.
`architecture-review` must follow successful readiness for the same binding.
Approval requires an accepted architecture review and the exact `APPROVED`
message, and binds the candidate/tree, criteria and policy hashes, readiness
and architecture-review digests, plus handoff. The CLI record is local
consistency evidence; it does not authenticate who supplied the message.

A changed candidate commit/tree, criteria, policy, architecture review, or
invalid handoff makes approval unusable; rerun the applicable gates and obtain
approval for the changed candidate. A successful readiness rerun on the same
candidate does not invalidate approval merely because incidental timing or
evidence bytes changed. `status` validates the current approval and current
candidate; it does not enumerate past approval attempts. GitHub state and
configured protections remain authoritative during integration.

### Execution history and retrieval

The general event wrapper instruments only `continue`, `checkpoint`,
`commit`, `review`, `architecture-review`, `approve`, `status`, `integrate`,
`resume`, and `workspace-audit`. Each event includes schema, event/execution
ID, command, repository path, feature branch when identifiable, UTC start/end
timestamps, monotonic elapsed seconds, success/failure outcome, exit code,
and a handled error message when applicable. Integration/resume events may
also carry `integration_id` and `candidate_commit`. The general event does
not store command stdout/stderr.

Handled failures from the instrumented commands are recorded as failures,
including nonzero command returns. Coverage is not universal: `start`, `execution-status`,
`verify-focused`, `verify-protection`, and `project-reconcile` do not receive
a general invocation event; focused verification instead writes its own
detailed unique receipt. Argument-parser failures happen before event
instrumentation. Unexpected exceptions outside the wrapper's handled error
types, or failure while writing the event, can also leave no general event.
Integration phase events are written during the integration operation and
are separate from its final invocation event.

Current retrieval is limited to:

- `continue --feature BRANCH`: the latest checkpoint and current worktree
  comparison, plus unfinished instrumented invocations for that branch.
  `running` means the coordinator holds its execution lock;
  `interrupted_or_completion_unrecorded` means the lock is free and no final
  event was recorded. The latter does not establish why completion is missing.
  On platforms without POSIX locking, the CLI warns that liveness monitoring is
  unavailable and reports unfinished invocations as `liveness_unknown`.
  Malformed running state, missing or unreadable locks, and invalid or
  mismatched completion events are reported as `invalid_running_record`,
  `invalid_lock`, and `invalid_completion_event`, respectively; an invalid
  completion event does not hide the invocation. An unreadable running record
  cannot be attributed to a branch and is reported alongside the requested
  branch's results. Failure to enumerate the running-state directory is an
  error, not an empty result.
- `execution-status --feature BRANCH`: the same unfinished-invocation report,
  even when an unfinished Git operation prevents `continue`.
- `status --feature BRANCH --criteria ...`: validity of the current approval.
- `resume --feature BRANCH ...`: recovery of one interrupted integration
  using its persisted state and remote GitHub/Git state, not a listing of
  integrations.
- `verify-focused --feature BRANCH`: creates a receipt for the current run;
  the command does not list earlier receipts.

The recorded child PID is the last observed process launched by the shared
check/hook runner, not proof that the child or its descendants are still
running. On POSIX, `child_liveness` reports whether that PID is absent,
inaccessible, or present (potentially reused or a zombie); it does not
authenticate process identity. A crash between process creation and recording
its PID can leave the child unknown. Git and GitHub subprocesses and
uninstrumented commands are not covered by this child observation. Inspect
unfinished work before taking action; monitoring does not terminate
processes, retry checks, confer readiness, or change the separate post-approval
integration recovery rules. An interruption before the initial execution state
is written cannot be reported. If recording a child fails, the check's output
is drained before the monitoring error is reported; the child is not terminated.

There is no CLI command or API to list/search historical lifecycle records by
lifecycle, work item, candidate, branch, or repository. Those fields are
present in some JSON records and can be inspected manually under the paths
above; the `task` owner string has no index. `project-reconcile` reads current
GitHub Project data and prints a result, but does not persist or search
lifecycle history. Historical analytics and a query interface are not
implemented or promised by this interface.

### Local-only persistence and recovery boundary

Lifecycle JSON lives in local Git metadata, not in the source tree, commits,
remote refs, or GitHub. A normal clone/fetch/push does not transfer
checkpoints, workspace audits, execution events, focused-verification
receipts, approvals, or integration journals. A fresh clone therefore starts
without those records even if it has the same source commits or a PR. Losing
the repository's Git metadata (including a linked worktree's per-worktree
Git metadata when it is pruned) loses the associated local records unless they
were separately backed up.

Committed candidate code and remote PR/CI/merge state have their own GitHub
and Git histories. `integrate` and `resume` consult those remote sources and
the local candidate-bound journal; they do not upload or reconstruct the
complete local execution/checkpoint/audit history. After a verified merge,
the source feature branch is cleaned up according to policy, while its local
lifecycle metadata is not automatically exported or pruned.
