# Security, privacy and pilot boundaries

## Implemented controls
- The local studio opens automatically through a loopback web proxy. Its credential stays on the server; browser requests carry no workspace key. Foreign host/origin and cross-site requests are denied. The direct API still enforces bearer credentials. Studio activity is attributed to its configured service actor, not a distinct signed-in person.
- Explicit bearer service credentials map to one tenant, actor and role. Tenant is never taken from the request body. Every voice/media/session lookup checks tenant ownership; foreign-tenant IDs appear missing.
- Internal mode requires one explicit speaker-authorization confirmation and activates usable references after audio checks. Separate reviewer verification and ten listening trials are optional gates of the `reviewed` API workflow, not the internal UI. Internal confirmation is labeled `internal-v1`, not independent verification. Revocation is committed before destructive media cleanup, and synthesis rechecks permission/profile version after inference.
- Media and consent evidence are Fernet-encrypted before local/S3 writes. Trial expected text is also encrypted. Originals, references and generated audio use private namespaces. Playback is authenticated and rechecks consent/expiry.
- User-created text is rendered as text by React. Model tools are restricted to a read-only, server-selected tenant knowledge search. No booking/payment/order mutation exists. Prompt instructions are not a guarantee against hallucination; adversarial and native-language factual tests remain required.
- WebSocket sessions use origin checks and hashed, atomic one-use 30-second tickets. Service bearer keys are not placed in URLs. Access logging is disabled for session URLs. Messages and audio uploads are bounded. New turns and interruptions invalidate in-flight generations; close/disconnect clears memory.
- Tenant admission is serialized through PostgreSQL transaction locks (SQLite write locks locally). Redis-backed rate limits fail closed when Redis is unavailable. A busy single TTS worker rejects excess work rather than creating an unbounded in-memory queue.
- Audit API returns metadata only, scoped to tenant; speech/consent text and raw audio are not in request metrics. The application offers no audit mutation endpoint. Tamper resistance against database administrators is not implemented.

## Required before an external/commercial pilot
1. Human authorization/liveness procedure, speaker rights and license/dependency/provenance review. This application does not automatically establish speaker ownership.
2. Organization user authentication/identity lifecycle (OIDC/SSO), scoped token issuance/rotation, MFA for reviewers, secret manager, external immutable audit sink and abuse reporting. Shared admin keys are a local pilot mechanism.
3. TLS, private worker network, least-privilege S3 identity, Redis ACL/TLS, encrypted database volumes and encrypted backups. Metadata/reference transcripts/session text are stored in the database; application media encryption does not encrypt every metadata column.
4. Production key rotation and restore drills, deletion accounting for S3 versions/replicas/backups, orphan-object reconciliation and a monitored retention scheduler. The current store deletes the current key; versioned-bucket historical copies require a lifecycle/deletion policy. A partially failed purge is denied for use immediately and retried by maintenance.
5. GPU isolation, worker/model timeout and restart tests, a measured bounded queue/retry policy, five-session load test, WebRTC/turn detection evaluation and real-device interruption measurement. There is no autoscaling/GPU job queue or telephony in this pilot.
6. Independent native-speaker quality panels, calibrated speaker-similarity models, multi-speaker rejection, per-language aligners and adversarial tool tests. Basic RMS segmentation is not a speaker or speech authenticity classifier.
7. Review Indian privacy/telephony/platform obligations with qualified advisers. No legal certification is asserted by this repository.

## Incident and deletion procedures
Disable affected credentials and ingress first; revoke the voice to deny use, then inspect tenant audit IDs without exporting private audio. Retry `scripts/maintenance.py` if storage deletion fails. Rotate compromised worker/API secrets and verify model digests before reopening. Retain only justified minimal incident audit data under the documented retention policy. Previously downloaded media and packets already delivered to a browser cannot be retracted.

Report security issues privately to the repository owner; never attach real speaker recordings or credentials to public issues.
