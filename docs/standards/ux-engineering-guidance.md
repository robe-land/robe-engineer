# Reusable UX Engineering Guidance

## Purpose and authority

This document captures reusable UX engineering principles for Robe Land
products. It guides design and implementation where product-owned decisions
leave room for judgment; it does not replace a product's approved requirements,
domain language, visual standards, accessibility obligations, or owner
acceptance.

The product owner remains authoritative for product-specific behavior and
appearance. A reusable principle must not be used to infer a new capability,
business rule, permission, or visual decision. Do not copy another product's
branding or assume a product-specific decision applies across products.

## Required constraints

- Preserve approved business rules, authorization, privacy, and domain
  distinctions. A visual reference does not authorize new capabilities or
  data.
- Meet applicable accessibility requirements. Use semantically correct
  controls with accessible names, keyboard operation, visible focus, readable
  contrast, and non-color state cues.
- Keep interface states truthful. Do not present synthetic content, missing
  capabilities, unlicensed imagery, or unavailable actions as real or active.
- Keep owner-approved design references, candidate-specific implementation
  screenshots, and trusted verification baselines distinct. Record source and
  approval context for references; bind screenshots to candidate, route,
  state, and viewport; change baselines only through their owning verification
  lifecycle.
- If an approved visual reference is unavailable and fidelity depends on it,
  state the limitation and request the actual artifact. A textual summary
  alone does not establish visual fidelity.

## Opinionated preferences

These preferences support good judgment but are not universal templates:

- Start from user intent. Make the next useful action apparent and emphasize
  information relevant to that task.
- Reduce cognitive load by grouping related information and removing
  redundant controls or status details that do not help the current decision.
- Minimize required interactions without weakening meaningful user control,
  consent, or transaction integrity. Avoid clicks that only confirm a
  successful operation; retain consequential decisions such as acceptance of
  applicable terms or rules.
- Simplify the user's workflow by organizing related operations around their
  goal, while preserving underlying rules and states.
- Use contextual navigation and progressive disclosure. Show information
  needed for the current decision first; keep deeper detail available when
  useful.
- Prefer familiar terminology, clear visual hierarchy, readable typography,
  generous whitespace, consistent alignment, and restrained accents.
- Keep related interactions and terminology consistent across routes while
  adapting presentation to the user's current context.
- Prefer whitespace and simple separation over repeated nested containers
  when grouping remains clear.
- Use meaningful imagery with traceable provenance and appropriate licensing.
  If appropriate imagery is unavailable, disclose the limitation and use an
  intentional fallback rather than implying a fabricated asset is authentic.
- Make responsive behavior intentional across wide and narrow viewports;
  preserve hierarchy, operability, and accessibility instead of merely
  shrinking a desktop layout.

## Reusable patterns

- **Contextual next action:** Make a useful next step apparent without
  blocking exploration. For example, foreground an upcoming prediction
  deadline in a participant experience while keeping detailed rules available
  in context. This reduces searching without hiding important information.
- **Interaction economy:** Avoid making the user repeat or confirm an action
  that has already succeeded. Keep explicit, consequential decisions, such as
  accepting applicable terms, distinct from redundant acknowledgments. This
  reduces friction without weakening consent or transaction integrity.
- **Automatic progression:** Once an operation succeeds and no further user
  decision is required, advance to the next useful task and provide concise
  confirmation. Do not skip explicit consent, eligibility choices, or other
  consequential decisions.
- **Workflow abstraction:** Group operations around the user's goal rather
  than exposing internal steps as separate destinations. For example,
  schedule browsing and predictions may be presented together as Play while
  retaining their distinct rules and states.
- **Progressive disclosure:** Present the information needed for the current
  decision first, with deeper details available when useful. Keep routine
  navigation focused and expose rules or explanations contextually.
- **Semantic affordance:** Use a link for navigation and a button for an
  operation. Style the control to communicate importance without changing its
  meaning or keyboard behavior.

## Anti-patterns

- **Redundant workflow steps:** Avoid a confirmation page that requires
  another click after an operation has already succeeded.
- **Implementation-shaped UI:** Avoid exposing query results, lifecycle
  internals, identifiers, or repeated status labels when the user needs a
  clear action or meaningful summary.
- **False fidelity:** Do not use unlabeled fixture content, fabricated
  imagery, or a passing old screenshot baseline to imply an approved design
  has been implemented.

## Representative visual verification

For meaningful visual changes, select representative routes, identities,
business states, and wide/narrow viewports. Prefer deterministic,
domain-valid synthetic fixtures; label them as test data and avoid production
mutations or unnecessary external-provider calls.

Compare candidate screenshots with accessible, approved design references.
Record route, state, viewport, runtime/candidate provenance, deviations,
responsive behavior, accessibility observations, and unavailable states.
Technical screenshot comparison provides evidence about implementation
consistency; it does not substitute for owner design or application
acceptance. Use the product's existing visual-verification and baseline
lifecycle, and do not add thresholds or change baselines merely to make an
intermediate design pass.
