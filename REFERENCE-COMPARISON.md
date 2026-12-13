# Weekly Rabbit release comparison

Reference revision `timer-tracker@1c993b68eb1c1171d420a5148ea8376fd8d5ed94`

Reviewed tree `cf6a06c480c92eea48e423ab604e0ba0d12f3bccfc4ac556ddb9c8e48886be58`

## Before editing

Rebuild scope on December 13, 2026. Restore the reference profile, browser time zone, account protections, import confirmation, report and navigation behavior. Reuse the reference deployment and database conventions while retaining the existing Weekly Rabbit schema and startup safeguards. Compare shared implementations and require independent review. The user requested weekly goal tracking, a separate database and deployment, and Timer Tracker account workflows. No approval was given for a manual time-zone control.

## Comparison

| Feature | Reference reviewed | Reused implementation | Difference | Decision | Evidence | Equivalent test |
| --- | --- | --- | --- | --- | --- | --- |
| Registration | auth.py and templates/account.html | templates/account.html | brand, goals, isolation | requested | User requested the same signup with Weekly Rabbit profiles and no timer defaults | tests/test_accounts.py |
| Login | auth.py and frontend/google-signin.js | auth.py | brand, isolation | requested | User requested separate Weekly Rabbit sign-in with Timer Tracker Google and recovery behavior | tests/test_accounts.py |
| Profile | templates/profile.html and profile_security.html | templates/profile.html | goals | requested | User requested weekly goal records in place of timer records. Same actions and confirmation screens | tests/test_accounts.py |
| Time zone | dashboard_time.py and static/js/app.js | dashboard_time.py | none | unchanged | Browser zone with offset fallback and no setting | tests/test_accounts.py |
| Navigation | templates/base.html and static/js/app.js | templates/base.html | goals, accomplishments, brand | requested | User requested separate Dashboard, Goals, Journal, Accomplishments and You | tests/test_week.py |
| Database | config.py and app.py | config.py | goals, isolation | requested | User requested weeklyRabbitDB. Preserve existing goal schema, queries, role and schema checks alongside shared account ORM | .github/workflows/boot.yml |
| Deployment | railway.toml and Dockerfile | Dockerfile | isolation, enforcement | requested | User requested a separate protected Railway service. Preserve existing database guard, unprivileged image and readiness checks | .github/workflows/boot.yml |
| Import | profile_import.py and static/js/profile-import.js | backup.py | goals, isolation | requested | User requested goal data. Use matching scheduled dates and preserve the existing signed account backup format | tests/test_accounts.py |
| Report | app.py and templates/time_report.html | reports.py | goals, brand | requested | User requested distinct goal units. Rank totals within each unit and retain period, CSV and print controls | tests/test_accounts.py |

## Verification

Compare the current working copy of Timer Tracker, including its account throttling patch. Pin the reviewed files in checks/baseline.json. The shared profile actions, forms and login checks run against normalized source hashes. Manual review covers goal-specific behavior.

The previous production revision 5a84c50 passed container and disposable PostgreSQL checks in GitHub Actions run 49168951087. Email delivery, Google callbacks and returning-user browser flows remain unverified. See [incident history](ERROR-SOLUTIONS.md). Update this review for each candidate.
