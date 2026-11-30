# UX Review (Workstream 5)

## Review Scope
Focused on high-frequency workflows touched by Workstreams 1-4:
- Engagement list and delete flow
- File Explorer planning workflow (Section 2000)
- Notification discoverability and actionability

## Severity Rubric
- P0: High risk of user error or control breach
- P1: Noticeable friction affecting speed/clarity
- P2: Quality improvements

## Findings and Actions

### P0-1: Prompt-based delete flow was unsafe and low-context
Status: Fixed

Problem:
- Browser prompts fragmented context and made sensitive-delete escalation confusing.
- Reason entry and identity confirmation lacked clear structure and validation affordances.

Fix:
- Added a structured modal in Engagements page with:
  - mandatory deletion reason
  - typed client-name confirmation
  - explicit sensitive-delete escalation checkbox when backend requires it
  - inline error messaging

Impact:
- Reduced accidental destructive actions.
- Improved control traceability and admin confidence.

### P1-1: Risk launcher discoverability in Planning section
Status: Fixed

Problem:
- Users had to know to switch tabs to start risk assessment.
- Preconditions were hidden in a separate workflow screen.

Fix:
- Added Section 2000 launcher card in File Explorer:
  - stage summary
  - readiness checklist
  - direct CTA into agent workflow

Impact:
- Faster onboarding and fewer mis-starts.
- Better alignment of planning artifacts and risk workflow entry.

### P1-2: Missing at-a-glance readiness signals
Status: Fixed

Problem:
- Users could not quickly tell why a run was blocked.

Fix:
- Added checklist status chips and item-level complete/missing indicators in launcher card.

Impact:
- Reduced trial-and-error navigation across steps.

## Additional Observations (Not yet scheduled)
- P2: Add keyboard focus trap and first-focus behavior to destructive modals.
- P2: Add subtle per-item hover hints for readiness checklist to explain each prerequisite source.
- P2: Add end-to-end UI coverage for launcher states (draft/running/complete/approved).

## Acceptance Notes
- Changes preserve existing RBAC behavior.
- No workflow gate or validator bypass introduced.
- Frontend build and backend tests remain green after changes.

## November 2026 follow-up

### P1-3: Engagement lock and override language was ambiguous
Status: Fixed

Problem:
- Users could not tell why sections were locked or how to unlock safely.
- "Override locks" wording hid role/safety implications.

Fix:
- Added lock reason + unlock condition tooltips.
- Renamed override action to "Enable Gate Override" with audit-logged reason prompt.

Impact:
- Better operator confidence and audit clarity.

### P1-4: Settings honesty gaps
Status: Fixed

Problem:
- Some settings appeared saveable despite pending backend.

Fix:
- Marked unfinished modules as `Soon` in settings navigation.
- Disabled save actions for non-backed pages.
- Implemented persisted firm profile with validation and audit event trail.

Impact:
- Reduced false affordances and support confusion.

### Deferred (low-risk backlog)
- Engagement file drag-drop with per-file upload progress.
- Resizable right-side file details panel with persisted width.
- Visual regression snapshots for light/dark key screens.
