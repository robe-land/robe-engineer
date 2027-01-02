# Robe Engineer governance strategy

**Status:** Strategic direction; Phase 1 obligations apply as stated below.
Future-phase capabilities are aspirations until separately approved.

## Purpose and principles

Robe Engineer establishes the minimum sufficient governance needed to deliver
production-quality software, then matures reusable practices through evidence
from delivery. The first production product in scope is RobēGames
(`robe-land/robe-app-games`), a free recreational product with meaningful
learning, audience-building, and strategic value. Its free status informs
risk assessment; it does not waive appropriate production safeguards or
presume the risk profile of a paid or regulated service.

The strategy follows five principles:

- **Risk-proportionate governance:** Match review, evidence, and controls to
  product impact, data, operational exposure, and change risk.
- **Production-quality by design:** Address foundational architecture,
  security, privacy, and quality concerns during development, not as late
  release surprises.
- **Progressive maturity:** Separate current release obligations from future
  capabilities; mature governance as delivery demonstrates its value.
- **Learning through delivery:** Use actual outcomes and findings to improve
  standards and reusable engineering support.
- **Intentional reuse:** Generalize practices only when they have proven
  useful across products; retain product-owned decisions where context matters.

The accepted [ecosystem architecture](./architecture/robe-land-ecosystem.md)
and [organizational architecture and repository taxonomy](./decisions/organizational-architecture-and-repository-taxonomy.md)
remain authoritative for capability relationships, ownership, and boundaries.
The [Robe Land ecosystem strategy](https://github.com/robe-land/.github/blob/main/docs/robe-land-ecosystem-strategy.md)
is authoritative for portfolio direction; this document remains authoritative
for Robe Engineer's maturity phases and governance obligations.
This strategy creates no repository, deployment, or service boundary.

## Emerging engineering tenets

The following owner-articulated tenets refine the five established principles
above. They are strategic guidance for engineering judgment, not twelve new
mandatory controls, lifecycle gates, or a compliance checklist.

| Emerging tenet | Relationship to the established strategy |
| --- | --- |
| Vision before execution | Establish the intended user and organizational outcome before selecting a solution or beginning work. |
| Ownership over risk transfer | Retain accountability for decisions and outcomes; a vendor or external service does not remove responsibility. |
| Composition over recreation | Build differentiated capabilities and compose suitable established components rather than rebuilding commodity platforms. |
| Evidence over narrative | Prefer observable engineering and product evidence over unsupported claims, political capital, or schedule narratives. |
| Enablement over bureaucracy | Make governance and internal platforms useful to delivery, self-service, and troubleshooting; keep controls proportionate. |
| Transparency over opaque abstraction | Favor inspectable requirements, contracts, tooling, and failure behavior over unexplained mandatory dependencies. |
| Expertise over hierarchy | Let relevant engineering expertise inform technical decisions; management should remove constraints and account for engineering evidence. |
| Evolution over perfection | Deliver bounded improvements, learn from their outcomes, and refine rather than waiting for speculative completeness. |
| Institutional learning over rediscovery | Preserve reusable decisions, evidence, and lessons in their authoritative homes so later work can build on them. |
| Automation over administration | Automate stable, repeatable work where it reduces effort or error while preserving human judgment and authorization where needed. |
| Lifecycle economics over initial cost | Consider integration, contractual, security, operational, coordination, migration, and exit costs over a capability's useful life. |
| Outcomes over process compliance | Evaluate process by the useful outcomes it supports; process completion alone is not evidence of value. |

These tenets complement risk-proportionate governance, production-quality by
design, progressive maturity, learning through delivery, and intentional
reuse. They do not displace existing review, readiness, owner-approval, or
authorization requirements. Governance and engineering abstractions are
themselves subject to evidence-based improvement; see
[Engineering observability and continuous improvement](./standards/engineering-observability.md).

## Lessons from enterprise engineering

The owner has described enterprise engineering experience in which vendor
dependencies and internal governance sometimes imposed costs or constraints
without sufficient technical value. Apply those lessons as context for
Robe Land's independent engineering approach, not as a blanket criticism of
healthcare enterprises, commercial vendors, or project management.

- Vendor dependencies can add integration, contractual, security,
  operational, and organizational coordination costs. Political capital
  should not substitute for technical merit or lifecycle evidence.
- Governance and internal platforms should not unnecessarily obstruct native
  platform capabilities or impose opaque, mandatory dependencies. Prefer
  transparent requirements, inspectable tools, self-service troubleshooting,
  and proportionate automated controls.
- Engineering processes should be owned and driven by people with the
  expertise and accountability to execute them. Planning and management
  should remove constraints and respond to engineering evidence rather than
  prioritize narratives or arbitrary timelines.

Governance processes and abstractions should be evaluated for their cost,
effectiveness, friction, and demonstrated value using suitable evidence.
This is a continuous-improvement objective, not a new instrumentation,
reporting, or approval gate.

## Phase 1 — Disciplined, production-quality delivery

Phase 1 supports RobēGames as the first production product. The following
obligations apply to its development and any initial production release.

### Preserve the existing delivery lifecycle

- Use the existing candidate-bound engineering lifecycle, automated
  verification, architectural review, and explicit owner approval. Do not
  replace these with this strategy or treat a successful check as release
  approval.
- Preserve independent review and branch protections required by each
  owning repository's accepted policy. This strategy does not add a universal
  GitHub reviewer count or override the [branch-protection policy](./decisions/branch-protection-policy.md).
- Keep architectural review and owner approval distinct. Follow the
  [lifecycle integration decision](./decisions/lifecycle-integration.md) and
  the owning repository's documented practices.

### Require architecture and Responsible AI assessment when triggered

- Obtain an Architecture Review Board (ARB) assessment before the initial
  production deployment and before deploying significant product or
  architectural changes. Record the assessment, decision, material findings,
  and follow-up ownership. The ARB assessment supplements rather than
  replaces lifecycle review, product-owner approval, or applicable
  repository-level controls.
- Before introducing AI capabilities, or materially expanding agent
  authority, complete and record a Responsible AI assessment proportionate to
  the capability and its risks. Record the scope considered, decision,
  material findings, and required mitigations or follow-up. No new Responsible
  AI skill or enforcement mechanism is established by this strategy.

### Maintain product-specific production readiness

- The product-owning repository maintains RobēGames' readiness criteria,
  findings and dispositions, accountable owners, and verification evidence.
  Criteria and evidence must reflect the actual product and deployment
  context; shared guidance does not substitute for product requirements.
- Address foundational risks in the development work that introduces them.
  Before production release, verify applicable readiness requirements and
  close release-blocking findings. Any permitted residual risk or deferral
  must be explicit, reasoned, assigned to an accountable owner, and approved
  under the product's existing authority; a deferred item is not implicitly a
  pass.
- The current product backlog vehicle is
  [robe-land/robe-app-games#41](https://github.com/robe-land/robe-app-games/issues/41),
  sequenced after its existing functional and exceptional-scenario
  acceptance. It retains its scope exclusions: this strategy does not
  authorize hosting, provider selection, or deployment.

Phase 1 does **not** require future reusable governance capabilities to be
implemented. Their absence is not a release blocker unless an applicable
product requirement or an explicit owner-approved decision makes a specific
capability necessary for that release.

## Phase 2 — Repeatable software delivery

After learning from actual delivery, mature reusable engineering skills,
artifact standards, reference architectures, deployment automation, and
operational practices where evidence shows that reuse will improve delivery.
Generalize proven capabilities to accelerate subsequent Robe Land products,
while keeping product-specific requirements and decisions with their owners.

These are future priorities, not additional Phase 1 release gates. The
grouped, unmilestoned backlog candidate is
[robe-land/robe-engineer#31](https://github.com/robe-land/robe-engineer/issues/31).

## Phase 3 — Mature software ecosystem

As the ecosystem grows, consider support for external contributors and
multiple independently operated products, shared engineering standards, and
increasingly automated governance. Progressively mature architecture,
security, data, Responsible AI, observability, and quality engineering
practices based on demonstrated needs and operating experience. Phase 3
describes direction, not a commitment or prerequisite for RobēGames.

## Future knowledge and orchestration direction

Owner-established objectives for continuous documentation and role-oriented
engineering support are long-term direction, not additional Phase 1 release
gates. The [engineering information architecture](./architecture/engineering-information.md)
records the related information ownership, provenance, privacy, and
technology-selection boundaries.

Maintain product and engineering knowledge in its owning repository and
prefer one authoritative source with appropriately derived audience views.
Assess documentation impact proportionately, including an explicit no-impact
disposition where justified. Generate or synchronize information
deterministically where it solves a demonstrated problem; AI-assisted
interpretation or explanation should cite its sources and receive review
appropriate to risk. A generated view, instruction read, or inferred status
does not become authority or prove application.

Use professional perspectives and adopted agents or skills selectively and
compositionally. They consume and cite authoritative information; they do
not maintain competing product state, requirements, decisions, or evidence.
Prefer deterministic mechanisms for stable repeatable work and invoke an
agent when interpretation or judgment adds value. Do not assume one agent per
profession, continuous operation, or delegation by default. Preserve human
authority over consequential decisions, scope changes, security and privacy
authorization, destructive actions, and acceptance. Surface meaningful
failures and exceptions rather than inferring success.

These objectives are tracked separately in [#61](https://github.com/robe-land/robe-engineer/issues/61)
and [#62](https://github.com/robe-land/robe-engineer/issues/62). Evaluate
effectiveness and recurring needs empirically before proposing broader
automation. Neither objective authorizes a documentation platform,
always-on agent, new lifecycle enforcement, or implementation of its
long-term sequence.

## Existing authoritative practices

This strategy consolidates direction; it does not duplicate or supersede
accepted sources:

- [Lifecycle integration](./decisions/lifecycle-integration.md) and the
  [engineering lifecycle guide](../README.md#engineering-lifecycle-cli).
- [Engineering information architecture](./architecture/engineering-information.md)
  for owner-established long-term information direction and its boundaries.
- [Branch protection](./decisions/branch-protection-policy.md).
- [Shared-resource ownership and publication](./decisions/shared-resource-publication.md),
  including versioned publication and provenance.
- [Relational Database Design](./decisions/relational-database-design.md)
  and the adopted [engineering skills](../skills/adopted/README.md), including
  Engineering Review, Test Strategy, Technical Debt Assessment, and
  Specification Authoring.

In particular, existing candidate-bound verification evidence and published
resource provenance remain in force. Future artifact-management work should
address demonstrated gaps without duplicating those controls. Material
relational data changes continue to follow the accepted data-design ADR and
skill; a broader data-architecture process is not implied. The ARB assessment
requirement above is specific to RobēGames Phase 1. It does not create a
standing central board for all products or extend the relational-design
ADR's review scope.

The Robe Engineer milestone **2. Bounded engineering improvements** and its
open issues robe-land/robe-engineer#28-#30 remain ahead of downstream
RobēGames acceptance work. This strategy neither changes their scope nor
reorders that approved delivery priority.

## Owner decisions still required

Before the corresponding Phase 1 trigger, the accountable owners need to
resolve:

1. **ARB operating model:** membership or designation, authority, assessment
   record location, and what qualifies as a significant product or
   architectural change.
2. **Readiness and risk acceptance:** the product-specific criteria, which
   findings block release, and who may accept any residual risk or approve a
   deferral. Issue #41 is the current tracking location; it does not itself
   establish these decisions.
3. **Responsible AI assessment ownership:** the assessment's accountable
   owner and reviewer, and proportionate criteria for the actual AI
   capability or authority change when one is proposed.
4. **Review independence:** whether the ARB assessment requires independence
   from the change author or any stronger separation than the owning
   repository's current accepted policy. No new global GitHub approval rule
   is established here.

Until decided, do not infer board membership, significance thresholds,
assessment templates, deployment authorization, or new mandatory controls
from this strategy. Record any resulting policy change through the
repository's established decision and approval practices.
