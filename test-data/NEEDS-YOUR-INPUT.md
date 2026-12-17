# Needs Your Input

The kit is complete and runnable as synthetic data, but these policy decisions should be confirmed before enforcement tests are finalized.

1. Client-request attachment policy
- Confirm final extension allow-list.
- Confirm MIME/magic-byte policy and reject behavior.

2. Editor callback network policy
- Confirm exact allowed editor host list per environment.
- Confirm redirect policy (strict same-host vs blocked).
- Confirm max callback payload size and timeout values.

3. Risk-agent staging boundaries
- Confirm whether additional domain-level limits should be enforced beyond current Pydantic/endpoint checks.

4. E-signature document handling
- Current flow stores metadata/signature text, not uploaded signed files.
- Confirm whether binary signature artifact upload/storage is planned.

5. Bulk import surfaces
- No bulk user import endpoint discovered.
- Confirm whether future CSV import is planned and desired schema.
