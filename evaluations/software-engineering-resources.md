# Evaluation: Principal and Software Engineer Resources

- **Disposition:** adopt focused canonical agent definitions and reusable
  skills; retain the archived source files unchanged.
- **Scope:** engineering agents, reusable methodologies, shared instructions,
  architectural references, and prompt conventions.
- **Distribution:** no installation or publication is authorized by this
  evaluation.

## Provenance and rights

The archived [Principal Software Engineer](../agents/sources/robe-event-platform/principal-software-engineer.agent.md)
and [Software Engineer Agent v1](../agents/sources/robe-event-platform/software-engineer-agent-v1.agent.md)
are preserved unchanged. The source index records both as exact matches to
`github/awesome-copilot` at commit
[`93fc8b9ee3ef56b9b5e7261e6ce92d314cb2c1cf`](https://github.com/github/awesome-copilot/commit/93fc8b9ee3ef56b9b5e7261e6ce92d314cb2c1cf),
with their blob IDs and the limits of the acquisition evidence. The upstream
MIT notice remains in the archived source directory's
[LICENSE](../agents/sources/robe-event-platform/LICENSE). The source files
do not identify individual authors; no additional authorship or acquisition
claims are made.

The adopted agents and skills are focused adaptations, not byte-for-byte
copies. Their catalog entries point to the source revision and this
evaluation; no source archive or license notice was altered or removed.

## Five-bucket disposition

| Resource bucket | Disposition |
| --- | --- |
| **Agents** | Adopt [Principal Software Engineer](../agents/adopted/principal-software-engineer.agent.md) for engineering judgment, technical leadership, design evaluation, implementation, and review. Adopt [Software Engineer](../agents/adopted/software-engineer.agent.md) for scoped implementation, maintainability, defect resolution, verification, and delivery. Keep the roles distinct and bounded by user and repository authorization. |
| **Skills** | Extract [Engineering Review](../skills/adopted/engineering-review/SKILL.md), [Test Strategy](../skills/adopted/test-strategy/SKILL.md), and [Technical Debt Assessment](../skills/adopted/technical-debt-assessment/SKILL.md). Reuse [Specification Authoring](../skills/adopted/specification-authoring/SKILL.md) and the [Engineering Lifecycle](../README.md#engineering-lifecycle-cli-setup) rather than repeating their methodologies. |
| **ADRs** | Use the [canonical ecosystem architecture](../docs/architecture/robe-land-ecosystem.md), accepted [organizational taxonomy](../docs/decisions/organizational-architecture-and-repository-taxonomy.md), [shared-resource publication decision](../docs/decisions/shared-resource-publication.md), and [lifecycle integration decision](../docs/decisions/lifecycle-integration.md). No unresolved architectural decision was exposed; no ADR is added or changed by this adoption. |
| **Instructions** | Consolidate pragmatic engineering fundamentals, bounded autonomy, efficient context/tool use, safe error recovery, proportionate documentation, and escalation guidance in the existing [Copilot instructions](../.github/copilot-instructions.md). |
| **Prompts** | Preserve intent-focused requests scoped to the current increment. Do not add mandatory procedural prompt templates, unconditional continuation, or automatic initiation of later increments. |

## Content assessment and extraction

The Principal source contributes pragmatic engineering judgment, technical
leadership, design evaluation, quality attributes, and review. The Software
Engineer source contributes implementation and maintainability guidance,
defect resolution, testing, error handling, and delivery. The adopted agent
profiles retain only role-specific responsibilities and link to the shared
instructions and skills instead of embedding reusable procedures.

The three skills consolidate review correctness, architectural alignment,
security, maintainability, relevant quality attributes, material risks, and
actionable findings; risk-based testing across unit, integration, contract,
and end-to-end levels with regression prevention and conditional performance
verification; and evidence-based debt identification, impact assessment,
prioritization, remediation, and selective issue tracking. Engineering
reviews explicitly allow and require an honest no-findings result when no
material issue is found.

The archived sources contain requirements that are not adopted:

- Unconditional zero-confirmation policies, assumed unrestricted authority,
  and autonomous execution beyond the user's or repository's scope.
- Mandatory per-action summaries, checklists, exhaustive reporting, and
  procedural prompt templates.
- Arbitrary file-size limits and mandatory comprehensive testing,
  benchmarking, coverage analysis, or issue creation regardless of risk or
  context.
- Automatic issue filing, automatic initiation of following increments, and
  personality impersonation.
- Long, broad, provider-specific tool lists whose names are not portable
  across supported agent harnesses.

Design patterns and engineering principles are retained only as context-aware
options. Testing, performance checks, documentation, and issue tracking are
proportionate to the behavior and risk being addressed. Escalation is for
material ambiguity, missing authorization, safety concerns, or genuine
blockers—not a substitute for routine judgment.

## Tool declarations

The adopted profiles declare only `read`, `search`, `edit`, and `execute`.
These built-in aliases are supported in the VS Code custom-agent reference;
reading and searching support investigation, editing supports requested
implementation, and execution supports relevant verification. No GitHub
MCP namespace, wildcard tool access, delegation tool, browser, or issue
creation tool is declared because neither role requires that additional
capability by default. Tool behavior remains harness-dependent.

The reviewed reference is the
[VS Code custom agent file reference](https://code.visualstudio.com/docs/agents/reference/custom-agent-file-reference)
(accessed 2026-11-29). It states that tool names and aliases depend on the
harness and lists these aliases for Copilot. The source agents' original
tool names were not carried forward.

## Validation and remaining boundary

The candidate uses the repository's `.agent.md` and `SKILL.md` conventions.
The agent definitions are deliberately not installed or published. Runtime
discovery and behavioral validation in a selected harness remain separate
follow-up work and are not claimed here. The archived originals and their
provenance records remain available for future comparison.
