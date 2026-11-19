# Changes after the initial pilot delivery

## 19 November 2026 — Explain blocked voice actions

A draft voice could offer export and trial generation before consent was verified, causing valid API 403 responses. The studio now disables these actions with visible guidance based on current consent, credential role, selected-language reference QC and TTS configuration. Regular synthesis additionally requires activation. No consent, tenant or role check was removed from the API.

Downloads now display the server's specific error detail instead of replacing it with a generic message. The React DevTools console message remains a normal development-mode notice.

Verification: nine frontend state/error-handling tests and thirteen targeted enrollment/synthesis API tests pass, as do the production frontend build and formatting checks. The new frontend tests also run in GitHub CI. Browser checks confirmed disabled export/trial controls and the pending-verification explanation. Actual speaker verification remains a human step; no consent was supplied or approved by the agent.
