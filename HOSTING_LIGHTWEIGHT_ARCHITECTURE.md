# Lightweight Hosting Architecture

## Goal

Keep the Render web service responsive and within free-tier limits. The web process must not perform long-running video, audio, 3D, or AI jobs inside a user-facing HTTP request.

## Target responsibilities

- **Render web service:** login, dashboard pages, validation, small API responses, and job enqueueing only.
- **Neon PostgreSQL:** durable records for channels, episodes, task queue, approvals, audit events, and asset metadata.
- **Cloudflare R2:** source videos, master references, derived media, renders, voice files, and licensed assets.
- **Separate job runner:** performs FFmpeg, AI calls, audio processing, and future 3D/render tasks. It fetches only one eligible task at a time.
- **Owner dashboard:** displays queued/running/blocked/completed jobs and review artifacts.

## Workload rules

1. Upload large media directly to R2 using short-lived signed upload URLs; the Flask process should not proxy large files.
2. Store only object keys, checksums, versions, sizes, and status in PostgreSQL.
3. Enqueue work as a small database record. Never run FFmpeg or an AI provider call inside a normal Flask request.
4. Process one heavy job at a time initially. Add concurrency only after measuring memory, CPU, and provider limits.
5. Use temporary local disk only while a runner is processing a job. Upload finished outputs to R2, then clean temporary files.
6. Keep master reference objects immutable. A new reference must be a new version with a new object key.
7. Use retry limits, timeouts, job leases, and checkpoints so interrupted work can resume safely.
8. Keep logs concise and avoid storing large media payloads in logs or database rows.

## Operating window

The production job runner may start new work only from **19:00 through 09:59 WIB**. At 10:00 WIB it must stop claiming new jobs. A job already in progress should finish its current safe step or save a checkpoint before pausing. The dashboard remains accessible to the Owner outside the production window.

## Free-tier reality check

Render Free web services can sleep while idle and are not an always-on worker. Neon and R2 keep durable data/media, but they do not execute the queue. A genuinely scheduled worker must use an execution option whose schedule, runtime, and free quota have been verified. Do not claim unattended overnight production until the runner and its wake-up mechanism have passed an end-to-end test.

## Migration order

1. Keep the current prototype stable and its tests green.
2. Move SQLite data access to Neon PostgreSQL and add migration tests.
3. Move uploads and outputs to R2; use signed URLs and checksum verification.
4. Change the web app to enqueue jobs rather than process media in requests.
5. Add the scheduled runner, WIB operating-hours gate, retries, and checkpoints.
6. Verify one complete test episode from upload through output and Owner review.

## Security

- Never commit API keys, database URLs, R2 secrets, or user media to Git.
- Put secrets only in the relevant host's environment/secret settings.
- Keep the repository free of private video, voice, and personal-photo assets.
- Never auto-publish to TikTok. Draft delivery remains conditional on official API approval and authorization.
