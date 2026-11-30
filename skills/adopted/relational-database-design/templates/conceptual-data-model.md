# Conceptual Data Model: <capability or bounded context>

> Describe domain meaning and ownership, not tables or engine-specific
> implementation. Remove sections that do not apply and resolve all
> placeholders before approval.

## Document control

| Field | Value |
| --- | --- |
| Owner / data authority | <team or role> |
| Status and revision | <draft / approved; revision> |
| Date | <YYYY-MM-DD> |
| Related decisions and contracts | <links> |
| Reviewers and approval record | <link or reference> |

## Purpose and boundary

- **Outcome supported:** <business or system outcome>
- **In scope:** <concepts and data responsibilities>
- **Out of scope:** <explicit exclusions>
- **Owning capability:** <service or consumer>
- **Sources of truth:** <authoritative owners for relevant facts>

## Domain concepts

| Concept | Meaning | Owner / source of truth | Lifecycle or state changes | Classification / handling |
| --- | --- | --- | --- | --- |
| <name> | <definition> | <owner> | <lifecycle> | <if relevant> |

## Relationships

State cardinality and optionality from both ends. Include the business
meaning, ownership direction, and any lifecycle or deletion implication.

| From | To | Cardinality / optionality | Meaning | Ownership or lifecycle rule |
| --- | --- | --- | --- | --- |
| <concept> | <concept> | <e.g. 1 to 0..many> | <meaning> | <rule> |

## Business invariants and lifecycle

- <Invariant, state transition, uniqueness meaning, or temporal rule>
- <Correction, deletion, retention, or historical requirement if applicable>

## Assumptions and open decisions

| Question or assumption | Evidence / impact | Owner | Resolution needed by |
| --- | --- | --- | --- |
| <item> | <impact> | <owner> | <date or milestone> |

## Conceptual review

| Reviewer / role | Decision | Date | Conditions or evidence |
| --- | --- | --- | --- |
| <domain/data owner> | <approved / changes requested> | <date> | <details> |
