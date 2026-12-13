# Recovery

Export Database creates a signed SQLite container holding one account's goal and log data. It excludes credentials. Restore requires the original account and signing key. Preview the file. Only logs on matching scheduled dates are replaced. Existing goals and unrelated dates stay intact. For overlapping dates, download a fresh backup and confirm within 15 minutes. If account data changes after preview, repeat preview and download. Limits are 25,000 goals or entries per table and 7.5 MB per file.

These exports do not replace infrastructure backups. Before a database change take a consistent PostgreSQL dump or provider snapshot and test restoration privately into an isolated database. Verify the schema, accounts, ownership, log totals and application behavior. Retain both sources. Obtain explicit approval before replacing production data. Keep keys separately protected. A code rollback does not restore records.

When an edit or archive has closed a goal version covering an incoming entry, the import stops before writing. Use a snapshot from after that change. Current goal settings stay intact.
