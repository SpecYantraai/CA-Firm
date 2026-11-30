# Phase 0 Report and Design

## Scope
This document captures the current-state assessment and design decisions used to sequence the five workstreams:

1. Phase 0 report and design
2. Workstream 2 (tree state) and Workstream 3 (notifications)
3. Workstream 1 (delete and Bin)
4. Workstream 4 (Run Risk Assessment launcher)
5. Workstream 5 (UX review and P0/P1 quick fixes)

## Baseline Findings

### File Explorer
- Tree state was reset across tab switches and page refreshes.
- Section/folder expansion state was not persisted per user and engagement.
- Keyboard expand/collapse behavior was inconsistent.

### Notifications and Review Awareness
- No durable in-app notification model existed for risk-agent and client-request events.
- Bell count and review queue count could diverge if sourced separately.
- Users lacked a dedicated review-oriented queue view.

### Delete and Bin
- Soft-delete did not have complete admin lifecycle management and retention controls.
- Frontend delete flow relied on browser prompts, which are error-prone and not auditable.
- Deleted engagements needed stricter access behavior for non-admin users.

### Risk Assessment Launch Path
- Users needed a visible launch entry point from Planning (Section 2000) where risk work begins.
- Readiness preconditions were available in session state but not surfaced in File Explorer.

## Design Principles
- Preserve existing approval gates and validator controls.
- Keep role-based boundaries explicit (Admin/Partner/Manager vs. non-privileged roles).
- Favor additive changes over broad rewrites.
- Keep user-visible state deterministic per user and engagement.
- Tie notification counts to a single backend source of truth.

## Delivered Design by Workstream

### Workstream 2: File Explorer Tree State
- Persist section/folder open state by user + engagement in local storage.
- Persist selected WP and explorer scroll position per session in session storage.
- Keep File Explorer mounted across tab switches to prevent state loss.
- Add keyboard ArrowLeft/ArrowRight expand-collapse semantics.
- Add Expand all / Collapse all controls.

### Workstream 3: Notifications
- Added backend Notification model and APIs for list/count/read/read-all.
- Added event hooks for risk-agent completion/failure and gate-pending review signaling.
- Added top-bar bell panel, unread indicator, and review queue integration.
- Added notifications and reviews pages for durable triage workflows.

### Workstream 1: Delete and Bin
- Added engagement soft-delete fields and bin lifecycle APIs (delete, restore, purge, purge-run).
- Added retention settings (default 30 days, bounded range) and scheduled purge processing.
- Added admin engagement-bin UI with search, retention policy, restore, and purge actions.
- Enforced deleted-engagement visibility and editability constraints in access paths.

### Workstream 4: Run Risk Assessment Launcher
- Added Section 2000 launcher card in File Explorer.
- Added readiness checklist surfaced from risk session state:
  - engagement context saved
  - financial statements uploaded
  - materiality confirmed
  - thresholds confirmed
  - MCOTABDs confirmed
- Added direct CTA to open Risk Assessment tab with stage-aware action text.

### Workstream 5: UX P0/P1
- P0 implemented: replace prompt-based delete flow with structured modal confirmation.
- P1 implemented: add persistent in-context risk launcher checklist in Planning section.

## Risk and Control Notes
- Risk-agent outputs remain draft until gate review approval.
- No bypass introduced for validator rules or gate controls.
- Deleted engagements remain admin-managed while hidden from non-admin views.

## Validation Summary
- Targeted notification tests pass.
- Full backend suite passes.
- Frontend production build passes.

## Follow-up Recommendations
1. Add end-to-end UI tests for delete modal and launcher checklist states.
2. Add notification hooks for additional lifecycle events as product scope expands.
3. Replace remaining naive UTC calls with timezone-aware equivalents in backend services.
