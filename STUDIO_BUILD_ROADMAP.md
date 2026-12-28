# Studio Build Roadmap

This roadmap is the source of truth for the Personal AI Video Studio. A GitHub Pages preview is a static dashboard only; the Flask backend must be separately deployed and configured before the studio can be used online.

## Current verified state

- The repository contains a static dashboard preview and a separate Flask backend prototype.
- The backend has password login, CSRF-protected forms/logout, brief analysis, one-video upload, FFmpeg 9:16 conversion, preview, and download.
- SQLite and Neon PostgreSQL adapters exist for studio metadata, episodes, tasks, approvals, activity history, master references, and the durable task queue.
- The Makeup Story channel and Razza, Tio, and Tania seed records are created automatically.
- The Head Producer can create a structured plan and role instructions for nine divisions.
- A queue worker can execute one role task per Owner click and save a text-only work document. It is not an autonomous always-on worker.
- Owner-only master reference upload is available at `/studio/references`, with a 50 MB limit, extension allowlist, unique storage names, SHA-256 checksums, immutable version records, and activity-log entries.
- QC is blocked until all eight other role tasks for the same episode are complete.
- Worker leases expire after 10 minutes. Expired tasks are recovered on a later claim, retried within the configured attempt limit, and marked failed after the limit.
- Production starts are restricted to 19:00–10:00 WIB. The dashboard itself is not restricted to those hours.
- The worker outputs are text/planning documents only. 3D modeling, rigging, animation, voice production, final rendering, and TikTok Draft delivery are not integrated.
- Render currently has no web service for this project. Deployment and health verification remain pending.

## Non-negotiable product rules

1. Owner is the only human authority and keeps final publishing control.
2. AI roles must never be shown as active or complete unless a real tool ran and produced a verifiable result.
3. Master reference files are immutable for worker roles. Store checksums and version metadata; workers receive read-only access and create derived copies/notes only.
4. QC Inspector checks the deliverable first. Head Producer reviews the QC report and grants internal ACC only when required checks pass.
5. TikTok delivery is Draft-only and requires official API app approval, permissions, and account authorization. Never auto-publish.
6. Record asset sources and usage permissions for music, sound effects, images, and footage.
7. Keep channel data separated. Makeup Story is the current focus; Sang Misteri remains separate; Doctor Stories stays planned until the Owner defines it.
8. Keep the project on free hosting tiers unless the Owner explicitly approves a paid service or billing change.

## Build phases

### Phase 02 — Secure application foundation
- [x] Add SQLite schema, version tracking, initial seed records, and Neon PostgreSQL adapter.
- [x] Add master-reference immutability protection.
- [x] Add authenticated overview API, password login, and CSRF-protected logout.
- [x] Add automated backend tests and GitHub Actions.
- [ ] Configure strong APP_PASSWORD, SECRET_KEY, ANTHROPIC_API_KEY, and CLAUDE_MODEL in hosting secrets.
- [ ] Connect the Neon pooled DATABASE_URL to the backend without exposing it in chat or Git.
- [ ] Deploy Flask backend to Render Free and verify /health and database connectivity.
- [ ] Confirm the repository is private before adding any non-public media or sensitive project material.
- Acceptance: Owner can sign in; metadata survives app restarts through Neon; unauthenticated requests cannot read private records.

### Phase 03 — Studio operations workspace
- [x] Add authenticated Flask operations board at /studio.
- [x] Create episodes and nine role-based tasks.
- [x] Persist task status changes and activity history.
- [x] Record explicit Owner manual review/revision decisions.
- [x] Add structured Head Producer planning and save all nine role instructions.
- [x] Enforce the WIB production window before AI planning, queue retries, worker claims, and starting production tasks.
- [x] Add durable idempotent task queue, one-task manual worker, bounded retries, and worker lease recovery.
- [x] Hold QC until all eight non-QC role tasks for the episode are completed.
- [x] Add route and queue tests for schedule gating, worker execution, retries, lease recovery, and QC dependencies.
- [x] Add an Owner-facing episode review form for manual ACC or revision decisions with audit logging. (QC-result evidence and automatic internal ACC gating remain future work.)
- Acceptance: Owner can create a Makeup Story episode, execute text planning tasks, and inspect status/results after refresh.

### Phase 04 — Reference and media handling
- [x] Add authenticated Owner upload UI, extension/50 MB validation, unique safe storage paths, immutable version registration, SHA-256 checksums, and upload audit events.
- [x] Add route tests for login protection, successful uploads, version increments, audit logging, and rejected file types.
- [x] Add a backend helper to calculate SHA-256 checksums and register successive immutable master-reference versions.
- [ ] Add read-only analysis copies and worker access controls; upload audit history is now recorded.
- [ ] Store source media, derived media, render outputs, captions, and asset-license notes separately.
- Acceptance: worker actions cannot alter or delete master references; derived outputs are traceable.

### Phase 05 — AI-assisted production
- [x] Connect the first Head Producer planning workflow.
- [x] Add a durable queue for role-based written work and retry/recovery controls.
- [ ] Add research/storyboard support with source records.
- [ ] Add visual video analysis through a capable vision service.
- [ ] Add actual editing jobs and reviewable media outputs.
- [ ] Add character continuity checks and evidence-based QC reports.
- [ ] Add a scheduled/background runner that respects the WIB window and hosting limits.
- Acceptance: each stage has an input, output artifact, status, and review record; no text-only result is represented as a media render.

### Phase 06 — Creative media capabilities
- [ ] Evaluate and connect suitable 3D modeling, rigging, animation, lighting/render, and voice/audio tools.
- [ ] Keep fictional character voices distinct and use only authorized voices/assets.
- [ ] Record licenses and provenance for every external asset.
- Acceptance: no 3D, motion, voice, or render task is marked complete without a real generated artifact.

### Phase 07 — Draft delivery and operations
- [ ] Verify TikTok Content Posting API eligibility, app review, scopes, and account authorization.
- [ ] Implement Draft-only delivery if approved; otherwise provide a clearly labeled downloadable final file.
- [ ] Add backups, retention controls, monitoring, and operational alerts.
- Acceptance: Draft delivery is verified end-to-end; public publishing remains a manual Owner action.

## Immediate next implementation

Continue Phase 04 by adding read-only analysis copies and worker access controls. Keep actual media bytes on the app filesystem only until a durable storage provider is deliberately selected. Render deployment remains paused by the Owner; do not configure billing, deploy, or claim online availability. Do not treat the studio as always-on or fully autonomous until a live deployment, persistent database, and a real background runner have all been verified.
