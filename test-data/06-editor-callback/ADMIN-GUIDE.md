# Admin Guide: External Editor Callback Safety Tests

Purpose:
- Reproduce callback URL-fetch behaviors safely using localhost-only mocks.

Use:
1. Start local server in `mock-server/localhost_callback_mock.py`.
2. Use scenario URLs from `scenarios.json` when invoking callback test payloads.
3. Capture current behavior for each case.

Mandatory safety:
- Localhost addresses only.
- No real internal/external targets.
