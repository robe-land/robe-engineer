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

The local, dependency-light lifecycle CLI supports readiness and
post-approval integration.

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
lifecycle readiness gate invokes it; verification alone does not record
approval or authorize integration.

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

`start` initiates a feature and prints the generated or reused branch. For an
already active feature, use `continue` with that branch; it never creates or
switches branches. For later `commit`, `review`, `architecture-review`,
`approve`, `status`, `integrate`, and `resume` commands, pass the feature
branch to `--feature`.

Install the repository pre-commit hook separately:

```sh
sh scripts/install-hooks.sh
```

The CLI stores lifecycle evidence and implementation checkpoint metadata
under Git's actual git directory. It derives branch, commit, worktree, review,
and candidate state from Git. Routine development uses the existing checkout;
the CLI does not create linked worktrees. `start` is for new work: it reuses a
clean generated local-only branch when one is checked out. Otherwise, it
requires a clean checkout of the configured base, fast-forwards it from
`origin`, and creates a collision-resistant local-only branch automatically.
It never stashes or switches directories to bypass a dirty checkout or
unrelated branch.

`continue --repo . --feature <branch>` resumes work on the existing current
feature branch, including when it tracks a remote and has uncommitted changes.
It reports the worktree changes without staging or modifying them, returns the
latest saved implementation checkpoint, and reports whether its path ownership
still covers the audited workspace. Establish that changes belong to the
active feature before editing or committing; if ownership is uncertain,
preserve the changes and ask only about that ambiguity. Use scoped commits and
do not include unrelated paths. The CLI refuses a pre-populated index.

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

These operations write structured execution events with outcome and elapsed
time under `.git/engineering-lifecycle-events/`. Checkpoints and
audits do not stage or modify source files, capture file contents, or confer
readiness, acceptance, or approval. Readiness review still requires a clean
committed candidate, so unresolved unrelated work must be kept out of the
candidate without stashing or resetting it. `resume` remains exclusively for
recovering an interrupted post-approval integration.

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
