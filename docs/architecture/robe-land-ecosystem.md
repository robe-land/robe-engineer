# Robe Land ecosystem architecture

This is the canonical conceptual overview of the Robe Land product ecosystem.
It places presentation, application, service, and platform capabilities in
logical layers; it does not prescribe repository, process, or deployment
boundaries.

![Robe Land ecosystem architecture](./robe-land-ecosystem.svg)

The editable [Mermaid source](./robe-land-ecosystem.mmd) is kept alongside the
rendered SVG. Colors follow the Robe Land brand assets: Mailflow is teal,
Robecruit indigo, shared capabilities slate, and Platform amber. Simple line
icons identify capability roles; explicit status labels prevent color from
being mistaken for implementation status.

See the [architecture collection](./README.md) for the event, email,
development, GCP-target, and engineering-enablement views.

## Relationships and boundaries

- Each product UI presents its corresponding application.
- Mailflow consumes shared communication capabilities.
- Robecruit consumes shared communication and job capabilities. It does not
  depend on the Mailflow application.
- Both service groups use shared Platform capabilities.
- Arrows express logical consumption, not a required network protocol,
  synchronous call, event flow, or deployment topology.
- The diagram's four layers are logical boundaries. A capability may share a
  repository, process, or deployment with another layer when that is the
  appropriate lifecycle; the overview does not authorize repository creation,
  splitting, renaming, or deployment separation.

## Implementation status

The diagram is a target-oriented conceptual view. Status below distinguishes
verified implementation from accepted direction and intended future work.
“Implemented” describes the evidence in the cited owner documentation; it
does not imply production deployment, complete integration, or a separately
deployed service. Capabilities without implementation evidence are not
asserted to be absent.

| Layer | Capability | Evidence and status |
| --- | --- | --- |
| Presentation | Mailflow UI — email management | Intended in this overview; a Mailflow UI implementation was not verified in the reviewed Mailflow architecture and README. |
| Presentation | Robecruit UI — job search management | Partly implemented: the React dashboard's Opportunities section uses the backend API; other metrics are example data and remaining navigation sections are not implemented. See the [frontend README](https://github.com/robe-land/robecruit/blob/develop/frontend/README.md). |
| Application | Mailflow — email rules, automation, and account configuration | Partly implemented: offline normalization, classification, policy and persistence components exist; Gmail workflows and persistence integration remain in progress. See [Mailflow architecture](https://github.com/robe-land/robe-app-mailflow/blob/develop/docs/architecture.md). |
| Application | Robecruit — job-search orchestration and candidate preferences | Partly implemented: the backend persists opportunities. Job-search orchestration and candidate preferences were not verified in the reviewed [backend README](https://github.com/robe-land/robecruit/blob/develop/backend/README.md). |
| Service | Shared communication — Gmail, Outlook, iCloud, email persistence, classification, and tagging | Partly implemented across existing owners, not as one verified shared service group: the Gmail service currently uses synthetic fixtures and does not include live Gmail access, persistence, or tagging; Mailflow has offline processing and application persistence components. Outlook and iCloud integrations and a shared extraction of these capabilities are intended, not established here. See the [Gmail service README](https://github.com/robe-land/robe-svc-communication-email-gmail/blob/develop/README.md), [Mailflow architecture](https://github.com/robe-land/robe-app-mailflow/blob/develop/docs/architecture.md), and [Mailflow ADR-0003](https://github.com/robe-land/robe-app-mailflow/blob/develop/docs/adr/0003-processing-and-policy-boundaries.md). |
| Service | Job services — job-board ingestion, matching, persistence, and opportunity analysis | Partly implemented within the Robecruit backend: opportunity persistence is documented. Separate reusable job services, job-board ingestion, matching, and opportunity analysis are intended; no separate service implementation was verified. |
| Platform | Shared messaging, observability, scheduling, and infrastructure | Partly implemented: the Event Platform documents a local Pub/Sub and PostgreSQL reference slice, with optional tracing. Scheduling and broader shared infrastructure capabilities are intended or not verified in this overview. See the [Event Platform README](https://github.com/robe-land/robe-platform-event/blob/develop/README.md). |

These implementation notes are a point-in-time summary, not new service
contracts or a replacement for the owning repositories' status documents.
Recheck those documents before treating a capability as implemented.

## Ecosystem administration and identity direction

The architecture must distinguish Robe Land ecosystem administration from
each product's platform administration. These commitments set boundaries for
future design; detailed responsibilities and operating mechanisms remain
open.

- Ecosystem administration requires aggregated visibility into product
  health, operational telemetry, security posture, and cost. Define the
  minimum useful aggregation, freshness and coverage, access controls,
  privacy and minimization, and audit requirements. Access to aggregate
  signals alone does not grant access to product-level records or product
  administration.
- Product platform administration remains responsible for authorization and
  administrative actions within its product. Ecosystem privileges do not
  automatically inherit product roles or bypass product authorization; any
  cross-scope access must be explicit, limited, and auditable.
- Firebase Authentication and Identity Platform are evaluation candidates
  only for ecosystem-wide identity covering single registration,
  cross-product sign-on, account linking, and shared account management. No
  provider or shared-account model is selected by this commitment. If
  authentication is shared, each product continues to make and enforce its
  own account and resource-authorization decisions.
- Until a separate architecture decision is accepted, existing product
  identity designs remain in force. In particular, this evaluation does not
  change Robe Games' product account model or its approved Firebase
  Authentication and application-authorization boundaries.

The responsibility model and aggregated-visibility requirements are tracked
in [robe-land/.github#15](https://github.com/robe-land/.github/issues/15);
Firebase's ecosystem identity suitability is tracked in
[robe-land/.github#16](https://github.com/robe-land/.github/issues/16). This
direction authorizes no implementation, provider upgrade or purchase,
central telemetry deployment, account migration, or product-candidate
changes.

## Existing decisions

This overview illustrates the accepted
[organizational architecture and repository taxonomy](../decisions/organizational-architecture-and-repository-taxonomy.md);
the taxonomy remains authoritative for logical ownership and naming.
Mailflow's accepted [processing and policy boundaries](https://github.com/robe-land/robe-app-mailflow/blob/develop/docs/adr/0003-processing-and-policy-boundaries.md)
require any future Robecruit consumption to use explicit versioned contracts
and validated preferences, and do not establish a current integration.
Mailflow's [versioned classification, tagging, policy, and evaluation history
decision](https://github.com/robe-land/robe-app-mailflow/blob/develop/docs/adr/0004-versioned-classification-tagging-and-policy.md)
continues to govern those Mailflow responsibilities. Neither ADR is changed
or superseded by this diagram.
