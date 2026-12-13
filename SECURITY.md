# Security Policy

## Supported version

Only the latest `main` (foundation releases are 0.x).

## Reporting

Report vulnerabilities privately to the repository owner
(LordSK-unethical) via GitHub private vulnerability reporting or a draft
security advisory. Do not open public issues with exploit details, and never
include real credentials, account data, or broker keys in reports.

## Foundation guarantees (tested)

- Simulation-only mode; no live execution path exists.
- No hardcoded secrets; credentials only via environment (`.env` gitignored).
- Risk engine independently validates every action; agents cannot bypass it.
- Agents have no database/broker access by architecture test.
- Structured logging excludes credential fields by design.

If any of these regress, treat it as a security bug and report it as above.
A future live-trading phase requires a separate ADR and security review.
