# Trackside agent instructions

For database, migration, fixture, configuration, or test changes, read
[the verification skill](.agents/skills/verify-trackside-db/SKILL.md) and its
[feature map](.agents/skills/verify-trackside-db/features/README.md) before testing.
This applies to Poteto mode and other coding agents.

Use real PostgreSQL through Docker, not SQLite or a mocked database. Keep
verification instances separate from the user's development instance. Record
what ran, its result, and what remains unverified. Never print real environment
files, credentials, or full development connection URLs into evidence.

Milestones 1 and 2 are implemented, including production read queries and native
handlers. HTTP endpoints and ingestion are later milestones. Do not describe
passing database/query tests as HTTP API or scraper proof.
