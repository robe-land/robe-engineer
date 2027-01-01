# Robe Land architecture

Explore the architecture from ecosystem boundaries through local and intended
deployment views. Each diagram has an editable Mermaid source beside its SVG.
These are documentation views, not runtime specifications; accepted ADRs and
the owning repositories remain authoritative.

The [Robe Land ecosystem strategy](https://github.com/robe-land/.github/blob/main/docs/robe-land-ecosystem-strategy.md)
describes portfolio direction. The [engineering governance strategy](../engineering-governance-strategy.md)
defines Robe Engineer's delivery maturity phases and current governance
obligations.

The [engineering information architecture](./engineering-information.md)
records owner-established long-term direction for durable evidence,
source ownership, provenance, privacy, and logical analytical views. It does
not select technology or authorize implementation. The engineering-enablement
diagram below shows current resource stewardship and candidate-bound delivery,
plus a dashed callout for owner-established long-term direction. That callout
does not imply current implementation, always-on agents, or general lifecycle
automation; the information architecture and governance strategy retain the
authoritative boundaries.

## Diagrams

| View | What it shows |
| --- | --- |
| [Ecosystem and responsibility boundaries](./robe-land-ecosystem.md) ([SVG](./robe-land-ecosystem.svg) · [source](./robe-land-ecosystem.mmd)) | Presentation, applications, shared services, Platform, and current-versus-intended status. |
| [Events and consumer-owned persistence](./event-flow.svg) ([source](./event-flow.mmd)) | Semantic events, Pub/Sub fan-out, independent consumers, local transactions, and owned projections. |
| [Email retrieval to persistence](./email-retrieval.svg) ([source](./email-retrieval.mmd)) | Gmail retrieval, normalization, event publication, persistence ownership, and the separate Mailflow application path. |
| [Local development and observability](./local-development.svg) ([source](./local-development.mmd)) | Isolated Compose environments, emulator, reference consumers, Workbench, and optional tracing. |
| [Intended GCP deployment](./gcp-target.svg) ([source](./gcp-target.mmd)) | Accepted GCP technology direction, explicitly separated from the local implementation and unresolved operations. |
| [Engineering enablement and delivery](./engineering-enablement.svg) ([source](./engineering-enablement.mmd)) | Current reusable agent/skill stewardship, opt-in publication, candidate-bound delivery, and explicitly non-implemented long-term direction. |

## Visual key

The diagrams use the Robe Land banner/icon palette: midnight `#0F172A`,
slate `#64748B`, off-white `#F8FAFC`, Mailflow teal `#0D9488`, Robecruit
indigo `#6366F1`, and Platform amber `#D97706`. Pale tints distinguish
categories; line icons are simple, editable SVG artwork. Labels, not color
alone, communicate capability status.

- **Implemented** means documented in an owning repository; it does not mean
  production deployed or fully integrated.
- **Partial / local** identifies a bounded implementation or local reference
  slice, not a complete product capability.
- **Intended** identifies accepted direction or a conceptual relationship,
  not an implemented service or deployment.
- **Dashed connectors** indicate optional, manual, cross-repository, or
  future paths; accompanying labels state which.

The [ecosystem overview](./robe-land-ecosystem.md) records detailed
capability evidence.

## Assessments

- [Historical engineering performance baseline (2026-12-27)](../assessments/2026-12-27-engineering-performance-baseline.md)
  and its [machine-readable measurements](../assessments/2026-12-27-engineering-performance-baseline.json)
  report persisted local lifecycle telemetry and verification effort. This is
  a point-in-time baseline, not a policy change or an analytics capability.
- [Ecosystem assessment (2026-11-30)](../assessments/2026-11-30-ecosystem-assessment.md)
  is a point-in-time review, **not an approved backlog**. Its recommendations
  are not implemented or promoted to architecture decisions by this diagram
  collection.

## Decisions and source repositories

- **Boundaries:** [organizational architecture and repository taxonomy](../decisions/organizational-architecture-and-repository-taxonomy.md).
- **Events and persistence:** Event Platform [ADR-0001: platform and deployment strategy](https://github.com/robe-land/robe-platform-event/blob/develop/docs/decisions/0001-platform-and-deployment-strategy.md), [ADR-0002: messaging and reliability](https://github.com/robe-land/robe-platform-event/blob/develop/docs/decisions/0002-messaging-and-reliability.md), and [ADR-0003: persistence independence](https://github.com/robe-land/robe-platform-event/blob/develop/docs/decisions/0003-persistence-independence.md).
- **Engineering resources:** [shared-resource publication ADR](../decisions/shared-resource-publication.md) and [lifecycle integration ADR](../decisions/lifecycle-integration.md).
- **Applications and services:** [Mailflow](https://github.com/robe-land/robe-app-mailflow), [Robecruit](https://github.com/robe-land/robecruit), [Gmail retrieval service](https://github.com/robe-land/robe-svc-communication-email-gmail), [email persistence service](https://github.com/robe-land/robe-svc-communication-email-persistence), and [Event Platform](https://github.com/robe-land/robe-platform-event).
- **Engineering and publication:** [robe-engineer](https://github.com/robe-land/robe-engineer) and [organization resources](https://github.com/robe-land/.github).

Owner documentation may change after these views are reviewed. Recheck its
status and accepted decisions before using a diagram to plan implementation.
