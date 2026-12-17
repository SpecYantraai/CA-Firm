# Notifications Architecture

## Purpose
Provide a consistent, permission-aware in-app notification system for audit workflow events, especially risk-agent runs and review actions.

## Backend Components
- Model: Notification in backend/app/models/models.py
- Service: backend/app/services/notifications.py
- API: backend/app/api/v1/endpoints/notifications.py

### Data Shape
Key fields:
- notification_id
- user_id
- event_type
- category
- title
- message
- engagement_id (optional)
- action_url (optional)
- needs_action
- is_read
- read_at
- created_at
- payload (JSON)

## API Endpoints
- GET /notifications
- GET /notifications/unread-count
- PATCH /notifications/{notification_id}/read
- POST /notifications/read-all

All list/count responses are filtered to engagement visibility so users cannot infer restricted engagement activity.

## Event Hooks (Current)
- risk_agent.completed: actor informed that run completed.
- risk_agent.gate_pending: reviewer/admin recipients informed that gate review is needed.
- risk_agent.failed: actor informed of failure; admins can be informed for operational visibility.
- client_request.reply: team informed when client file is uploaded.
- engagement.deleted: deletion event recorded and surfaced.

## Recipient Strategy
- Direct actor notifications for completion/failure feedback loops.
- Recipient expansion via engagement_recipient_ids for review and privileged recipients.
- Exclusion support to avoid duplicate self-notifications where needed.

## Frontend Integration
- API client: frontend-build/src/api/index.js (notificationApi)
- Top bar bell and review dot: frontend-build/src/components/layout/TopBar.jsx
- Full list page: frontend-build/src/pages/NotificationsPage.jsx
- Review queue page: frontend-build/src/pages/ReviewsQueuePage.jsx

## UX Rules
- Bell and review counts share one backend source of truth.
- Needs-action notifications are first-class and filterable.
- Notifications include action_url to route users quickly into context.

## Test Coverage
- backend/tests/test_notifications.py covers:
  - unread count and mark-read flow
  - visibility filtering
  - client request reply hook
  - engagement delete hook
  - risk-agent complete/failed and gate-pending creation

## Operational Notes
- Notifications are additive and do not replace event log/audit log records.
- Notification payload is intentionally compact and UI-driven.
- Future event growth should maintain category/event naming conventions.
