# Errors and solutions

Check this log before a release. Search by error text and verify the environment matches. Keep production incidents open until the affected deployment passes its checks.

## WR-001 · Railway worker boot failure · Open

**Reported** — December 13, 2026 at 13:23. Deployment revision and log timezone unverified.

**Symptom** — Gunicorn on Python 3.14 reported `HaltServer 'Worker failed to boot.' 3`. The supplied excerpt begins in worker shutdown. It does not include the original exception.

**Impact** — The affected server failed to start. Live availability has not been verified.

**Root cause** — Unknown. Missing variables reproduce a startup failure locally. There is no evidence yet that the deployed service is missing those variables.

**Action taken** — Commit 3dbdad5 validates configuration before forking workers and reports missing names, a short secret or a storage failure without printing values. Startup database connections are closed before Gunicorn forks. This improves diagnostics and does not resolve an unknown service configuration.

**Resolution procedure**

1. Identify the affected Weekly Rabbit service, environment, deployed revision and first exception before the shutdown. Record the exception class and sanitized message.
2. For a missing setting, configure the named variable on that service. Check DATABASE_URL, SECRET_KEY (at least 32 characters) and REQUIRE_EXISTING_DATABASE=1. A private local environment file is not automatically deployed by a Git push.
3. For a storage error, verify the intended database, schema weekly_rabbit, version, runtime role and connectivity. Do not initialize a replacement database or disable the guard. For an import error, reproduce it inside the built image and correct the dependency or image contents.
4. Redeploy the corrected revision or settings. Confirm both workers stay up, /health responds, sign-in works, an authorized test account can save and reload a goal, and another account cannot see it. Record the revision and evidence before closing.

**Checks so far** — With the private deployment configuration, the local production entry point reached Neon and returned health and sign-in pages. Removing DATABASE_URL and SECRET_KEY separately reproduced failures with the correct missing names. [Linux container run 2](https://github.com/carlosgandara/weeklyRabbit/actions/runs/49166107729) passed with disposable PostgreSQL. Railway verification remains outstanding.

## WR-002 · First container readiness request reset · Resolved

**Observed** — December 13, 2026. [Linux run 1](https://github.com/carlosgandara/weeklyRabbit/actions/runs/49165994531) failed with `curl: (56) Recv failure: Connection reset by peer` immediately after starting the container.

**Cause** — The probe could run before the application was listening. The original retry policy did not cover a connection reset.

**Fix** — Commit 3dbdad5 retries the read-only readiness request up to ten times, with one second between attempts and an eight-second per-attempt timeout. The workflow still fails if readiness never succeeds.

**Verification** — [Run 2](https://github.com/carlosgandara/weeklyRabbit/actions/runs/49166107729) reproduced the initial reset, recovered on retry and passed. All 19 tests passed, two workers started and the checks covered health, sign-in, JavaScript and protected-page redirects.

**Prevention** — Keep the production boot workflow on pushes and pull requests. Diagnose worker exits separately from transient startup timing.

## Entry template

- ID, date, environment, revision and status
- Symptom and user impact
- First actionable error and sanitized evidence
- Confirmed cause or open questions
- Corrective action and rollback
- Verification results, regression check and remaining work
