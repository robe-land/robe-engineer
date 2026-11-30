# Physical ERD: <capability or bounded context>

> Map an approved logical model to a selected database engine. This is design
> documentation, not generated DDL. State unresolved target-engine decisions
> instead of implying portability.

## Document control

| Field | Value |
| --- | --- |
| Owner / data authority | <team or role> |
| Status and revision | <draft / approved; revision> |
| Date | <YYYY-MM-DD> |
| Logical model revision | <link and approved revision> |
| Target engine and version | <selected engine/version required for final approval; unresolved is preliminary only> |
| Related migrations / release | <links or identifier> |
| Reviewers and approval record | <link or reference> |

## Workload and physical boundaries

- **Application and transaction boundary:** <owning capability and atomic
  work>
- **Access patterns:** <important reads/writes, filters, joins, ordering>
- **Expected volume and concurrency:** <estimates/evidence and growth>
- **Performance / availability targets:** <only applicable requirements>
- **Schema or namespace ownership:** <engine-specific boundary>

## Physical ER diagram

<Insert a reviewed physical ERD or link to it. Identify engine-specific
objects only where they are material to the design.>

## Physical objects

| Logical entity | Schema / table | Column | Engine type / precision | Null / default / generation | PK / FK / UNIQUE / CHECK | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| <entity> | <schema.table> | <column> | <type and rationale> | <rule> | <constraint> | <mapping> |

## Indexes and query support

| Index / constraint | Columns and order | Workload or invariant served | Write / storage trade-off | Validation evidence |
| --- | --- | --- | --- | --- |
| <name> | <columns> | <query / uniqueness / integrity> | <impact> | <plan, test, or pending> |

Do not add indexes solely because a column exists. Explain specialized
features, partitioning, denormalized projections, or materialized views only
when a requirement supports them.

## Transactions and concurrency

- **Atomic unit and consistency requirement:** <scope>
- **Isolation / locking semantics:** <engine-specific behavior and need>
- **Competing updates / lost-update handling:** <policy>
- **Retries, idempotency, and duplicate handling:** <policy>
- **Cross-service effects:** <local boundary and coordination; no distributed
  transaction implied>

## Security, audit, and data lifecycle

- **Roles and least-privilege access:** <engine-specific roles/boundaries>
- **Sensitive data and exposure controls:** <classification, minimization,
  logs/exports>
- **Change detection / audit behavior:** <requirement and selected mechanism,
  or why none>
- **Retention, correction, deletion, archival:** <requirements and behavior>

## Evolution and migration

- **Current and target schema revisions:** <revision>
- **Compatibility / deployment ordering:** <readers/writers and sequence>
- **Backfill or transformation:** <scope, validation, restart/recovery>
- **Migration failure and rollback/forward recovery:** <approach>
- **Data validation and integrity checks:** <evidence>
- **Operational authorization required:** <owner process; not granted by
  approval of this model>

## Scaling and unresolved risks

| Concern | Evidence / threshold | Proposed response | Why optional techniques are or are not justified |
| --- | --- | --- | --- |
| <concern> | <evidence> | <response> | <rationale> |

## Physical-model approval

An unresolved target engine or version permits preliminary review only and
does not authorize material implementation. Record final approval only after
the selected target is represented in this model.

Record architectural review and repository-owner approval as distinct
activities. An architecture-capable person or agent may perform the review.
The reviewer and repository owner need not be different humans unless
repository policy requires it; the repository owner retains explicit
approval authority.

| Activity | Reviewer / approver (person or agent) | Logical revision reaffirmed | Physical revision | Decision | Date | Conditions / evidence |
| --- | --- | --- | --- | --- | --- | --- |
| Architectural review | <architecture-capable person or agent> | <revision> | <revision> | <accepted / changes requested> | <date> | <details> |
| Repository-owner approval | <repository owner> | <revision> | <revision> | <approved / changes requested> | <date> | <details> |
| Security/privacy review (if required) | <reviewer> | <revision> | <revision> | <decision> | <date> | <details> |
