# Robe Land Shared Application Experience Standard

**Status:** Approved on 2026-12-10.

This standard defines reusable interaction and navigation behavior for Robe
Land applications with shared product shells and multiple workspaces. It does
not define product-specific destinations, business capabilities, visual
identity, or authorization policy.

## Shared navigation

- Keep primary product navigation available across viewport sizes. Use
  responsive layouts that preserve access to destinations without relying on
  a hidden global navigation panel.
- Make the product mark and wordmark a consistent link to the ordinary
  product home experience.
- Avoid duplicating that home destination in primary product navigation.
- Keep workspace navigation contextual to the active task. Distinguish it
  from primary product navigation and avoid duplicate destinations.
- Keep Guests' header actions limited to authentication. Authenticated Users
  receive notification and account controls appropriate to existing
  capabilities.

## Workspace context and switching

- Use the authenticated account menu to expose administrative workspaces only
  when existing authorization data confirms access. The menu is a discovery
  mechanism, not an authorization boundary; server-side authorization remains
  authoritative for every operation.
- Map only to implemented, authorized workspaces. Do not expose placeholder
  destinations or imply capabilities that do not exist.
- Switching workspaces changes the current working context only. It does not
  change identity, assigned roles, or permissions.
- Clearly identify the active administrative workspace. Preserve a clear,
  persistent path back to the ordinary product experience.

## Accessibility and product ownership

- Use semantic navigation and account controls with visible keyboard focus and
  clear accessible names. Keep navigation operable at narrow viewports.
- The owning application defines its destinations, terminology, capability
  mappings, and visual design. Product-specific treatments belong in that
  application's authoritative guidance and must not be generalized here.

## Acceptance checks

- Primary product navigation and the brand link remain available on desktop
  and mobile layouts.
- Administrative workspaces appear only for authenticated Users with
  existing authorized capabilities; direct access is still enforced by the
  application and its server-side checks.
- Workspace switching does not alter identity or authorization, and the
  active administrative context and ordinary product return path are clear.
- Product-specific destinations and visual treatments are defined only by
  the owning product's standards.
