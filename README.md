# Personal AI Video Studio

Private web workspace for an AI-assisted animated video production studio.

## Studio organization and SOP

The planned studio has 10 seats total: the human Owner plus 9 AI worker roles. The roles, responsibilities, production workflow, master-reference protection, QC process, and TikTok draft-only policy are documented in [STUDIO_TEAM_AND_SOP.md](STUDIO_TEAM_AND_SOP.md).

## Phase 02 — backend foundation (in progress)

- SQLite database module added with version tracking and persistent records for channels, characters, episodes, tasks, approvals, activity history, and master references.
- The initial Makeup Story characters (Razza, Tio, Tania) and the three known channels are seeded automatically.
- Flask initializes the database on startup and exposes an authenticated, read-only `/api/studio/overview` endpoint.
- Master reference rows are protected by database triggers against update and deletion. New versions must be added as new records.
- This is a foundation only: the backend still needs deployment to a private host with persistent disk, environment secrets, tests, and operational verification.

## Current MVP status

The current application is an early prototype, not yet the complete multi-agent 3D animation studio:
- Password-protected login (no public registration); logout and master-reference uploads are authenticated and CSRF-protected.
- Owner-only `/studio/references` accepts PNG/JPG/WEBP, PDF, TXT/MD, MP4/MOV/WEBM, and WAV/MP3 up to 50 MB. It stores unique file copies, records SHA-256 checksums, creates immutable versions, and writes activity-log entries.
- GitHub Actions runs automated tests for database seeding, master-reference immutability and uploads, login access control, CSRF protections, task queue behavior, and production-window rules.
- Paste a campaign brief / SOP.
- Upload one raw video (MP4, MOV, MKV, WEBM; max 500 MB).
- Claude creates a checklist and caption/hashtag suggestions from the brief and filename.
- The Owner can request a structured Head Producer plan for an episode; it fills task instructions for all nine divisions and records unresolved questions/dependencies.
- After a valid plan is saved, the nine role tasks are added idempotently to a persistent SQLite/Neon queue. The Owner can run one queued role agent at a time during the WIB production window; each agent produces a reviewable text document, records its result, and supports bounded retries. QC is held until all eight other role tasks for that episode are completed. A worker lease expires after 10 minutes; the next claim recovers expired work, retrying within the attempt limit and failing it after the limit. Queue status `queued` means waiting; `completed` means the text document was generated, not that a video/3D/voice asset was produced.
- FFmpeg converts the video to 9:16 (1080x1920).
- Preview and download.

**Important limitations:** the current MVP does not visually inspect footage, create 3D animation, perform motion capture, operate nine autonomous worker agents, or upload to TikTok drafts. It must not claim these tasks are complete. The TikTok draft integration requires an approved app, the correct permissions, and account authorization. Public publishing remains under the Owner's control.

## Required environment variables

Set these in the hosting provider's secret/environment settings. Never commit API keys or passwords to GitHub.

- `APP_PASSWORD`: a strong private app password.
- `SECRET_KEY`: a long random secret used to sign login sessions.
- `ANTHROPIC_API_KEY`: your Claude API key.
- `DATA_DIR`: optional; defaults to `./data`. For persistent hosting storage, point this to the mounted disk path (for example `/var/data`).
- `CLAUDE_MODEL`: optional model name; verify a currently supported Anthropic model ID before configuring it.

## Run locally

1. Install Python 3.12 and FFmpeg.
2. Install dependencies: `pip install -r requirements.txt`.
3. Set `APP_PASSWORD`, `SECRET_KEY`, and optionally `ANTHROPIC_API_KEY`.
4. Run: `python app.py`.
5. Open `http://localhost:10000`.

## Deploy

Use a Docker-capable host. Build from this repository using the included Dockerfile and start command. Configure the environment variables above in the host dashboard and attach persistent storage mounted at `/var/data`. A free host may sleep or have ephemeral storage; reliable 24/7 availability and persistent video files may require a paid plan. Do not deploy publicly without setting a strong `APP_PASSWORD` and `SECRET_KEY`.
