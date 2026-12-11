# Security remediation (not applied)
- Inspect ownership and purpose of public.rls_auto_enable before revoking EXECUTE from PUBLIC, anon and authenticated. Validate trigger behavior in an isolated database first.
- Keep RLS enabled; define tenant-specific policies only after confirming access model. Never expose service_role to clients.
- Add rate limits and request size limits before public AI calls; use mock OpenAI and Twilio in tests. Disable outbound alerts by default in preview.
- Review shared password authentication, dependency lockfile and branch protection before release.
- No production SQL or paid API calls authorized for this audit.
