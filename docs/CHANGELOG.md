# Changes after the initial pilot delivery

## 19 November 2026 — Simplified internal team workflow

Replaced the dashboard and review-heavy enrollment with four focused sections: Voices, Playground, Assistant and Settings. Internal enrollment uses a single speaker-authorization confirmation; it does not require an evidence form, separate reviewer login, or ten listening-trial ratings. Saving a recording now runs audio checks and enables usable references automatically. Draft exports work, new references can be added directly, and advanced details are collapsed. Existing data is preserved. Speech synthesis still requires a configured model worker and a same-language reference.

Verified with 39 API tests, 11 frontend tests, production build and lint/format checks. Desktop and small-screen browser checks confirmed the shorter voice setup and four-section navigation. Existing speaker permission was not approved on the user's behalf.

The prior fix below describes the old reviewed workflow, which remains available through the API with `WORKFLOW_MODE=reviewed`.

## 19 November 2026 — Explain blocked voice actions

A draft voice could offer export and trial generation before consent was verified, causing valid API 403 responses. The studio now disables these actions with visible guidance based on current consent, credential role, selected-language reference QC and TTS configuration. Regular synthesis additionally requires activation. No consent, tenant or role check was removed from the API.

Downloads now display the server's specific error detail instead of replacing it with a generic message. The React DevTools console message remains a normal development-mode notice.

Verification: nine frontend state/error-handling tests and thirteen targeted enrollment/synthesis API tests pass, as do the production frontend build and formatting checks. The new frontend tests also run in GitHub CI. Browser checks confirmed disabled export/trial controls and the pending-verification explanation. Actual speaker verification remains a human step; no consent was supplied or approved by the agent.
