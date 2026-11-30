# Evaluation: Relational Database Design

- **Status:** Adopted as a canonical Engineering skill and accepted
  architectural decision.
- **Reviewed:** 2026-11-29.
- **Scope:** Cross-repository relational modeling guidance and reusable
  documentation templates; runtime persistence remains owned by each
  service or consumer.

## Existing guidance and boundaries

The Event Platform's ADR-0001 establishes PostgreSQL 17 locally and Cloud SQL
for PostgreSQL in GCP as an initial platform direction, not a universal
engine requirement. ADR-0002 separates semantic event contracts from
consumer storage and specifies local transactional behavior only where
required. ADR-0003 makes persistence mapping, schemas, and evolution
consumer-owned, while allowing shared physical database infrastructure
without shared data ownership. The accepted organizational taxonomy assigns
each service its own internal state and data model.

The Event Platform contains consumer-owned PostgreSQL projections with
transactional deduplication and migration/access-control examples. These
are implementation precedents, not a shared schema or persistence service.
The Gmail service currently documents no application-database persistence;
its event contract and workflow identity do not establish an email storage
model. No email persistence design or implementation is part of this
adoption.

The new ADR and skill add the shared modeling and approval guidance not
specified by those decisions. Transactional relational designs default to
3NF, while dimensional and other specialized models remain available when
requirements justify them. Optional techniques are not mandated.

## Approval model

Architectural review and accountable repository-owner approval are separate
activities, recorded distinctly for logical and physical models. An
architecture-capable person or agent may perform the review. The repository
owner retains explicit approval authority; the same human may perform both
activities unless the repository establishes a stronger
separation-of-duties requirement. Final physical approval requires the
selected database engine and version.

## Provenance and rights

The skill and templates are independently authored from the user-approved
requirements and architectural review. No third-party text or code is
included. The independently authored resources are licensed under the
repository's MIT license.

## Adoption and publication

The canonical skill and supporting templates are maintained under
`skills/adopted/relational-database-design/`; the accepted ADR is in
`docs/decisions/relational-database-design.md`. Shared publication is a
separate, versioned step through the established `robe-land/.github`
mechanism. This record will be updated with the published tag and verified
local installation evidence when that step completes.
