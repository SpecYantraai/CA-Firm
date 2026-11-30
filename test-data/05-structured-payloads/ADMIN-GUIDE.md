# Admin Guide: Structured Payload Fixtures

Purpose:
- Validate staged endpoint schema and boundary behavior.

Coverage:
- details, materiality, thresholds, scope, run, review, approve.
- Includes valid fixtures and min/max/min-1/max+1 boundary sets.

Use:
1. Submit `valid.json` first for each stage in sequence.
2. Submit corresponding `boundary-*` and `invalid-*` files.
3. Record pass/fail and exact server error for negative cases.
