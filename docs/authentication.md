# Accounts

Enable Brevo with ENABLE_EMAIL=1, EMAIL_FROM, BREVO_API_KEY and PUBLIC_URL. Verify the sender first. Register an unused disposable address and follow the link within an hour. The link opens a password and consent form. Confirm that expired links, reused links and missing confirmations fail. Test password reset, password change, sign-out and session revocation.

Google requires ENABLE_GOOGLE=1, GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET and PUBLIC_URL. Register the exact HTTPS callback at /google/callback. Test login and registration separately. Verify the provider callback and tracker session separately. An unknown Google identity requires password setup and both confirmations. A matching account email alone cannot link a Google identity.

Use python -m unittest discover -s tests. Mock callbacks and delivery cover application behavior only. Live delivery, OAuth client configuration, policy review and browser testing are release checks. Keep tokens, query strings and account data out of logs.
