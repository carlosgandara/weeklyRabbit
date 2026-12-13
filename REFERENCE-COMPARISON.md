# Weekly Rabbit release comparison

Reference revision `timer-tracker@1c993b68eb1c1171d420a5148ea8376fd8d5ed94`

Reviewed tree `f51298f9ce1879dc10ec10a61d89965299977dd6c6e2d5914019bf3edd6cb3d2`

## Before editing

The requested change is release enforcement. Preserve the current product during this review. The user requested weekly goal tracking, a separate database and deployment, and Timer Tracker account workflows. No approval was given for a manual time-zone control.

## Comparison

| Feature | Reference reviewed | Reused implementation | Difference | Decision | Evidence | Equivalent test |
| --- | --- | --- | --- | --- | --- | --- |
| Registration | auth.py and templates/account.html | auth.py | Weekly Rabbit branding and goal account | requested | User requested Timer Tracker registration for Weekly Rabbit | tests/test_accounts.py |
| Login | auth.py and frontend/google-signin.js | frontend/google-signin.js | Weekly Rabbit session scope and separate profiles | requested | User requested independent Weekly Rabbit accounts | tests/test_accounts.py |
| Profile | templates/profile.html and static/js/app.js detect browser zone | templates/you.html | Manual zone control and inline security actions | open | No approval for extra controls. Compare profile and browser zone behavior again | tests/test_accounts.py |
| Navigation | templates/base.html uses Timer, Weekly Journal, Activities and You | templates/base.html | Dashboard, Goals, Journal, Accomplishments and You | requested | User requested separate goal management, logging, journal and accomplishments | tests/test_week.py |
| Database | config.py and app.py require existing hosted storage | storage.py | Separate goal schema and custom database adapter | open | Separate Neon database requested. Adapter needs review against the reference | .github/workflows/boot.yml |
| Deployment | railway.toml and Dockerfile use Gunicorn and health checks | railway.toml | Worker configuration and startup checks differ | open | Compare worker and startup behavior before release | .github/workflows/boot.yml |

## Verification

The previous production revision 5a84c50 passed container and disposable PostgreSQL checks in GitHub Actions run 49168951087. Email delivery, Google callbacks and returning-user browser flows remain unverified. See [incident history](ERROR-SOLUTIONS.md). Update this review for each candidate.
