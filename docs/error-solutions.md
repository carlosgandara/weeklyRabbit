# Errors and solutions

Check this log before a release. Search by error text and verify the environment matches. Keep production incidents open until the affected deployment passes its checks.

## WR-001 · Railway worker boot failure · Resolved

**Reported** — December 13, 2026 at 13:23. The [Railway production deployment](https://railway.com/project/b28e415e-8abf-49a1-9e05-1463f68fe8f1/service/aac3e2bb-2537-4ee3-97a6-91e4b19f1867?id=18cc68d7-bef5-4bbe-bd61-2d583312b994&environmentId=25bcfd80-81d1-44eb-91b2-29ba6fcca0f4) used commit da5b331.

**Symptom** — Gunicorn on Python 3.14 reported `HaltServer 'Worker failed to boot.' 3`. The supplied excerpt begins in worker shutdown. It does not include the original exception.

**Impact** — [Production status history](https://api.github.com/repos/carlosgandara/weeklyRabbit/deployments/8519636642/statuses) shows initial success at 13:22:43 Pacific followed by failure at 13:23:52 on December 13, 2026. The preceding deployment was marked inactive at 13:23:23. The next deployment of cc7bfdf also crashed 69 seconds after the initial success signal.

**Root cause** — The production service lacked DATABASE_URL and SECRET_KEY. The preloaded process reported both missing names. The private deployment environment file was excluded from Git and the image, so its values had to be set in Railway.

**Action taken** — Commit 3dbdad5 validates configuration before forking workers and reports missing names, a short secret or a storage failure without printing values. Startup database connections are closed before Gunicorn forks. The service variables were then applied to Weekly Rabbit production only. No database schema or storage changes were needed.

**Resolution procedure**

1. Identify the affected Weekly Rabbit service, environment, deployed revision and first exception before the shutdown. Record the exception class and sanitized message.
2. For a missing setting, configure the named variable on that service. Check DATABASE_URL, SECRET_KEY (at least 32 characters) and REQUIRE_EXISTING_DATABASE=1. A private local environment file is not automatically deployed by a Git push.
3. For a storage error, verify the intended database, schema weekly_rabbit, version, runtime role and connectivity. Do not initialize a replacement database or disable the guard. For an import error, reproduce it inside the built image and correct the dependency or image contents.
4. Redeploy the corrected revision or settings. Confirm both workers stay up, /health responds, sign-in works, an authorized test account can save and reload a goal, and another account cannot see it. Record the revision and evidence before closing.

**Checks so far** — With the private deployment configuration, the local production entry point reached Neon and returned health and sign-in pages. Removing DATABASE_URL and SECRET_KEY separately reproduced failures with the correct missing names. [Linux container run 2](https://github.com/carlosgandara/weeklyRabbit/actions/runs/49166107729) passed with disposable PostgreSQL. [Railway deployment 52dbff78](https://railway.com/project/b28e415e-8abf-49a1-9e05-1463f68fe8f1/service/aac3e2bb-2537-4ee3-97a6-91e4b19f1867?id=52dbff78-2dc8-4d68-be2f-1251a99dce5a&environmentId=25bcfd80-81d1-44eb-91b2-29ba6fcca0f4) started commit cc7bfdf with two workers. Health, sign-in, static assets, signed-out redirects, authenticated goal creation, logging, Journal, reports, Accomplishments, sign-out, persistence and separation between two disposable accounts passed on the public service. Both test accounts were removed. Email registration and Google were disabled and remain separate launch requirements.

**Prevention** — Before the first deployment, confirm required variables exist in the intended service environment. Check live status again at least two minutes after startup. A local file is not a service configuration.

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

## 2026-12-13 · Registration rebuild
Linux CI run 49168743346 failed before tests when Flask-SQLAlchemy tried creating /app/instance as a non-root user. Local Windows tests passed. Use an absolute SQLite URI with the existing connection factory and keep the image unprivileged. Recheck the image and a disposable PostgreSQL registration before rollout.

Brevo rejected a local recipient-free check with HTTP 401 due to IP restrictions. Production access, delivery and recovery remain open pending a check from the deployed service and a controlled inbox. Check provider authorization before changing sender settings.

Linux run 49168852978 passed the container tests then failed at PostgreSQL startup with ModuleNotFoundError for psycopg. Specify postgresql+psycopg2 for the installed driver. Keep the disposable PostgreSQL boot and registration check in CI.

### 2026-12-13 · Release 5a84c50
CI run 49168951087 passed the non-root image build, 19 tests and PostgreSQL registration, isolation and Gunicorn checks. The two startup issues above are resolved. Email and identity responses were simulated in CI. Verified a backup before adding account tables and confirmed runtime access afterward.

Railway deployed revision 5a84c50 successfully with two workers. Health, login, registration, forgotten password and the Google bundle returned 200. Signed-out requests for the dashboard and profile redirected. The recipient-free Brevo probe returned HTTP 401 with an outbound IP rejection. Email registration and reset remain blocked. Authorize the observed address in Brevo after confirming the rejection, then verify actual delivery and repeat after any outbound IP change. Keep IP restrictions enabled.

Browser origin access was denied. Customer registration is unverified. Test verification and recovery with a controlled mailbox, both Google entry points with new identities, callback, session creation, goal logging, sign-out and returning sign-in with saved data. Do not close this incident until those checks pass.

2026-12-13 21:58 UTC · After the owner authorized the rejected outbound IP, the same Railway deployment restarted with two workers and zero startup errors. The sender-only Brevo probe now returned 400 missing_parameter as expected for a request without a recipient. IP rejection resolved. Browser origin permission remains blocked. No message sent. Delivery, verification, recovery and interactive sign-in remain open.

## 2026-12-13 · Reference comparison failures
GitHub run 49170128084 flagged profile, database and deployment differences despite passing smoke tests. The independent review found the manual profile zone, missing account action protections and a whole-account restore in place of date matching. The old restore deleted all owned goals. No live restore was performed. Reused Timer Tracker account screens, locking, throttling, date selection, history handling, backup confirmation and report layout. Verified local date-boundary, password revocation and matching-date preservation tests. Pin shared behavior, test failures and require an independent review of each changed tree. Hosted customer workflow verification remains open.

The second reviewer reproduced an import against an ended recurring goal version. Restoring by ID attached progress to a closed version after a goal edit. Both preview and apply now reject conflicts before writing. Regression test checks that 2 pages logged against a 12-page target still leave 10 pages. Browser origin access for local interactive verification was denied.

## 2026-12-13 · Production release de62660 and Brevo IP rejection
GitHub runs 49171127118 and 49171236797 passed reference, container and PostgreSQL checks. Railway deployment 790a6f74-ec24-4bed-bd06-81eacfc96f76 waited for CI, then started successfully with one worker and no startup exceptions. Read-only checks before and after confirmed the expected Weekly Rabbit database and populated users, goals, logs and sessions. No schema migration was performed.

Open incident. The sender-only probe returned HTTP 401 after the Railway outbound address changed from the previously authorized address. Email registration and reset are blocked. An authorized Brevo administrator must compare the current Railway rejection with the Brevo security log and authorize only the confirmed outbound IP. Repeat the recipient-free check and verify actual mail, links, Google callback, login and saved progress in an authorized browser. The Hobby plan lacks static outbound IPs. Recheck after each deployment. No plan or allowlist changes were made. Browser policy blocked interactive verification.

## 2026-12-13 · One visit counted twice
A read-only aggregate for two-visit goals showed repeated one-unit entries within two seconds and no two-unit entries. The original form accepted multiple submissions. The precise input event is unknown. Block repeat clicks during save and claim each form ID once inside the existing locked write transaction. The attempts table stores opaque receipts for at least 24 hours. Progress now shows the amount logged and the target. Tests replay the same form, verify one saved row, then submit a fresh form immediately. No historical records were corrected automatically. Confirm the deployed browser behavior separately.

The user selected Hobby. The browser denied access to Brevo settings, so the current outbound address must be confirmed after rollout and authorized by the account owner. Keep IP restrictions enabled.
