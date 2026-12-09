# Security / 安全说明

Kiro BYO is a local host extension. Treat installation packages and host integration patches as executable code. Install only trusted builds, use local host preflight, maintain backups and retain Crew's approval, tool permissions and rollback requirements. Do not disable these checks to resolve compatibility errors.

For a vulnerability, use the repository's private vulnerability reporting feature if enabled, or privately contact the repository owner. Do not publish live API keys, management credentials, local account data, private prompts or exploitable reproduction details in public issues. A useful report includes the BYO build ID, Crew version, OS, sanitized error category and a minimal redacted reproduction.

Provider API keys, management authorizations, custom tool credentials, sessions, telemetry, private plugin sources and local logs are not release artifacts. The public package's exclusion and secret-pattern checks are a defense-in-depth measure, not proof that no sensitive content exists. Review any new files before committing. `release_approved=false` remains authoritative pending real host and provider verification.
