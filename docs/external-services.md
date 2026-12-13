# External services

- Railway runs the Linux Docker image. To change hosts deploy the same image and variables separately, check database access, update BASE_URL and OAuth redirect settings, then switch traffic. Retain the old service for rollback.
- Neon hosts standard PostgreSQL. DATABASE_URL selects storage. Move via a verified PostgreSQL backup and test restore. Preserve account IDs and Google subjects. Compare record counts and write behavior before switching.
- Brevo and Google use the variables in authentication.md. Set ENABLE_EMAIL or ENABLE_GOOGLE to 0 to disable the corresponding actions. Verify an alternative sign-in and recovery path first. Provider calls live in auth.py and frontend/google-signin.js via Neon Auth. Replacing an identity provider requires a verified migration or explicit user relinking.
- GitHub stores source and revision history. To move source hosts preserve history and reconfigure deployment triggers.

Provider switching and end-to-end hosted recovery have not been tested.
