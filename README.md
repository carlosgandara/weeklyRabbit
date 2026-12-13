# Weekly Rabbit

Weekly Rabbit tracks goals from Monday through Sunday. Log progress in the Dashboard, set targets in Goals, view daily results in Journal and review completed goals in Accomplishments. You contains password, account, backup and report controls.

This repository is independent of Happi Rabbit. The original single-user prototype is preserved in commit 4db71e4. The account app uses a separate database. Never deploy the prototype publicly.

## Local development

Use Python 3.12 and SQLite 3.35 or newer with serialization enabled. On Windows, from this folder run

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests
```

Copy .env.example to .env only if the latter is absent. Generate a unique private SECRET_KEY. For a new empty local database only, run `python storage.py init` with the virtual environment activated. For existing databases run `python storage.py` to check readiness. Run `python app.py` and open http://127.0.0.1:5178/. Configure an identity or email provider before registering. The automated tests use disposable data and simulated providers.

## Hosting

The Docker image runs Gunicorn. The deployment target is Railway with PostgreSQL on Neon. Brevo delivers email verification and reset links. Google sign-in uses Neon Auth. Run `npm ci` and `npm run build:neon-auth` for local Google sign-in. There is no automatic database setup on startup.

- [Deployment and rollback](docs/deployment.md)
- [Storage](docs/database.md)
- [Accounts](docs/authentication.md)
- [External services](docs/external-services.md)
- [Backups](docs/backup-recovery.md)
- [Goal rules](docs/goal-rules.md)
