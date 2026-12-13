# Accounts

Enable Brevo with ENABLE_EMAIL=1, EMAIL_FROM, BREVO_API_KEY and BASE_URL. Verify the sender first. Register an unused disposable address and follow the link within an hour. Choose your password and confirm age and policies on /register. Open the email link, confirm verification and sign in at /login. Confirm that expired links, reused links and missing confirmations fail. Test password reset, password change, sign-out and session revocation.

Google requires ENABLE_GOOGLE=1, NEON_AUTH_BASE_URL and an enabled Google provider in Neon Auth. Trust the exact HTTPS site origin for /neon-account/signin and /neon-account/signup. Rebuild with npm ci and npm run build:neon-auth after frontend changes. Weekly Rabbit stores separate identity mappings, sessions and passwords. Set a dedicated JWT_SECRET_KEY. Test login and registration separately. Verify the provider callback and tracker session separately. An unknown Google identity requires password setup and both confirmations. A matching account email alone cannot link a Google identity.

For an older Weekly Rabbit schema, verify a backup before running python storage.py upgrade-auth once with schema ownership. Grant runtime access to the new tables. Keep the previous image available for rollback and leave additive tables intact.

Test password change under /profile/password and account deletion under /profile/delete. Both require the current password. Check sign-out across devices.

Use python -m unittest discover -s tests. Mock callbacks and delivery cover application behavior only. Live delivery, OAuth client configuration, policy review and browser testing are release checks. Keep tokens, query strings and account data out of logs.
