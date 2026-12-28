# Studio Build Roadmap

This roadmap is the source of truth for turning the static preview into a usable production workspace. A green GitHub Pages deployment only publishes the static dashboard; it does not run the Flask backend or AI workers.

## Current verified state

- GitHub Pages preview is deployed from `index.html`.
- The dashboard navigation, team directory, channel cards, rules, and temporary Owner photo preview are browser-side UI only.
- The Flask app in `app.py` is a separate prototype. It has password login, a brief form, a single video upload, Claude text analysis of the brief/filename, FFmpeg 9:16 conversion, preview, and download.
- There is no persistent project database, task queue, multi-agent orchestration, visual video understanding, 3D pipeline, voice generation, TikTok draft integration, or verified 24/7 hosting yet.

## Non-negotiable product rules

1. Owner is the only human authority and keeps final publishing control.
2. All nine AI roles are workflow responsibilities. A role must never be shown as active or complete unless a real tool ran and produced a verifiable result.
3. Master reference files are immutable for worker roles. Store a checksum and version metadata; workers receive read-only access and may only create derived copies/notes.
4. QC Inspector checks the deliverable first. Head Producer reviews the QC report and grants internal ACC only when all required checks pass.
5. Approved videos may be sent to TikTok Draft only after the official API app, permissions, and account authorization are verified. No auto-publishing, ever.
6. The editor must document asset sources and usage permissions for music, sound effects, images, and footage.
7. Keep channel data separated. Initial active focus is Makeup Story; Sang Misteri remains separately managed; Doctor Stories stays planned until the Owner defines it.

## Build phases

### Phase 02 — Secure application foundation
- Choose and configure a persistent hosting service for the Flask app.
- Configure strong `APP_PASSWORD`, `SECRET_KEY`, and API keys only in host secrets, never in Git.
- [x] Add SQLite persistent database storage and initial schema version tracking.
- [x] Add tables for channels, characters, episodes, tasks, approvals, activity logs, and master references.
- [x] Add database-level protection against updating/deleting master reference records.
- [x] Add authenticated read-only API endpoint for studio overview.
- [x] Keep the public GitHub Pages preview separate from backend secrets and private media.
- [x] Add automated tests for schema, login access control, CSRF-protected logout, and master-reference immutability.
- [x] Change logout to authenticated POST with CSRF validation; upload validation still needs a separate review.
- [ ] Deploy Flask backend to a private host with a persistent disk and configure secrets there.
- Acceptance: Owner can sign in; data survives app restarts; unauthenticated requests cannot read private records.

### Phase 03 — Studio operations workspace
- [x] Add authenticated Flask operations board at `/studio`.
- [x] Create episodes for the selected channel and persist synopsis/status.
- [x] Generate nine role-based workflow tasks per episode.
- [x] Persist task status changes (pending, in progress, blocked, completed) and activity history.
- [x] Record explicit Owner manual review/revision decisions; never label these as AI Head Producer approvals.
- [x] Add first Head Producer planning endpoint: produce a structured episode plan and role instructions for all nine divisions; save as task notes without falsely marking production complete.
- [x] Enforce the WIB production window before requesting an AI production plan or starting a task.
- [x] Add parser tests for valid JSON, missing divisions, and malformed responses.
- [ ] Add automated route tests for episode creation, task updates, and approval records.
- [ ] Deploy the backend before treating the board as usable from the public Pages dashboard.
- Acceptance: Owner can create a Makeup Story episode and see each task and its real status after refresh/login.

### Phase 04 — Reference and media handling
- Add upload and versioning for master references with immutable worker permissions.
- Add checksum verification, read-only analysis copies, and audit history.
- Store source media, derived media, render outputs, captions, and asset license notes separately.
- Acceptance: worker actions cannot alter or delete the master reference; all derived outputs are traceable.

### Phase 05 — AI-assisted production
- [x] Connect a first Head Producer planning workflow that creates a structured episode plan and instructions for each division.
- [ ] Extend the Head Producer into a durable queue coordinator for story proposals, scripts, scheduling, task assignment, retries, and progress reporting.
- Add research/storyboard support with source records.
- Add visual video analysis only through a capable vision service; do not pretend filename/brief analysis is visual inspection.
- Add editing and FFmpeg jobs with reviewable outputs.
- Add character continuity checks and QC reports.
- Acceptance: each stage has an input, output artifact, status, and review record.

### Phase 06 — Creative media capabilities
- Evaluate and connect suitable 3D modeling, rigging, animation, lighting/render, and voice/audio tools.
- Keep fictional character voices distinct while using only voices/assets with permission.
- Record licenses and provenance for every external asset.
- Acceptance: no 3D, motion-capture, voice, or render task is marked complete without a real generated artifact.

### Phase 07 — Draft delivery and operations
- Investigate official TikTok Content Posting API eligibility, app review, scopes, and account authorization.
- Implement Draft-only delivery if approved; otherwise provide a clearly labeled downloadable final file.
- Add retry handling, logs, backups, retention controls, and operational monitoring.
- Acceptance: draft delivery is verified end-to-end; public publishing remains a manual Owner action.

## Immediate next implementation

Phase 02 schema and basic access-control tests are implemented in CI; logout now uses authenticated POST + CSRF. Backend deployment remains blocked on selecting persistent storage and configuring host secrets. Phase 03 now includes the first structured Head Producer planning step; full autonomous worker execution and operations-board route tests remain pending. Do not connect the public Pages preview directly to secrets or private media.
