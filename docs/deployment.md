# Release checklist

1. Verify the intended Railway project and create or select a dedicated Weekly Rabbit service. Never repoint another product. Inspect the source branch and deployment triggers. Use a reviewed commit from this repository.
2. Confirm the database name and role privately. Use the existing initialized weekly_rabbit schema. Keep a verified snapshot before schema or storage changes. Do not run storage.py init on a deployed database.
3. Set DATABASE_URL, a unique random SECRET_KEY of at least 32 characters, REQUIRE_EXISTING_DATABASE=1 and PUBLIC_URL for the final HTTPS origin. Keep the signing key stable across redeploys. Configure email or Google registration before inviting users. Keep credentials in Railway variables, outside source control. Use the Dockerfile and configure /health as the health check. No volume is needed for PostgreSQL.
4. Verify the deployed commit, /health, sign-in redirect, and dashboard. With a dedicated test account verify registration, goal creation, log, journal, sign-out, sign-in and account isolation. Check existing records before and after redeployment. Save the deployment ID and sanitized results.
5. If health or authentication fails, stop rollout. Inspect the failure stage and configuration. Redeploy the previous compatible account-app image without changing storage. Never roll a public service back to the single-user prototype. Database restore is a separate operation.

Review the policy copy, provider settings and backup retention before public release. The first release requires actual email and Google flow testing for each enabled integration.

Check [Errors and solutions](error-solutions.md) before release. Update the matching incident with the deployed revision and verification results.

## Mandatory comparison

Before editing, record the reference revision and intended scope in REFERENCE-COMPARISON.md. Stage the reviewed changes and run `python checks/reference.py --fingerprint`. Record that value as the reviewed tree only after comparing the entire staged change to the reference. The fingerprint covers tracked non-Markdown files in the Git index. Review Markdown separately. Include a row for each additional affected feature. Use unchanged with difference none, requested or approved with the actual user instruction, or open for unresolved work. Never self-approve.

Run `python -m unittest discover -s checks` and `python checks/reference.py`. Push to a review branch first. Both reference and smoke must succeed on the candidate before promotion to codex/weekly-rabbit. Confirm Railway Wait for CI is on. Manual deploys, previous revisions, configuration changes and workflows without the reference job are outside this protection. Never use those paths to bypass a failed check. Record real browser results separately.
