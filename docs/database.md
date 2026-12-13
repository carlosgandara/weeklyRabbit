# Storage

Use a separate local accounts.db or a PostgreSQL URL via DATABASE_URL. SQLite weekly.db remains an independent prototype file. There is no automatic import or ownership assignment.

Run python storage.py init only on a new, explicitly selected empty database using setup privileges. PostgreSQL uses schema weekly_rabbit. The runtime role needs schema usage, read access to wr_schema, read/write access to application tables and sequence usage. Use TLS. Check readiness with python storage.py. Each account owns goals and dependent logs. PostgreSQL writes lock the affected account row. New target versions take effect at the start of the selected current week.

For schema upgrades take a verified backup, test an additive migration on a copy, verify ownership and counts, and confirm rollback compatibility before deployment.
