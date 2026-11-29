---
name: test-strategy
description: Select proportionate, risk-based tests for changed behavior and regression prevention.
---

# Test Strategy

Start from the behavior that must hold and the risks introduced by the
change. Choose the smallest set of existing checks that gives credible
evidence; do not require every test level for every change.

- Use **unit tests** for isolated logic and edge cases.
- Use **integration tests** for interactions across components or service
  boundaries.
- Use **contract tests** when compatibility or shared interface behavior is
  material.
- Use **end-to-end tests** for a small number of important user journeys or
  cross-system outcomes that lower-level tests cannot establish.

Cover changed behavior, relevant failure paths, and regressions with assertions
that would distinguish the correct behavior from the defect. Prefer a focused
regression test for a fixed defect when practical. Reuse the repository's
test tools and conventions; do not impose coverage targets or new frameworks.

Assess performance with representative measurements when the change affects a
performance-sensitive path, resource use, or a stated performance objective.
Do not require benchmarks for unrelated changes.

Report which checks ran, their actual results, and any material gaps or
limitations. A test plan is not evidence that tests passed.
