# Personal AI Video Studio

Private web workspace for campaign brief analysis with Claude and vertical video conversion with FFmpeg.

## Current MVP
- Password-protected login (no public registration).
- Paste campaign brief / SOP.
- Upload one raw video (MP4, MOV, MKV, WEBM; max 500 MB).
- Claude creates a checklist and caption/hashtag suggestions from the brief and filename.
- FFmpeg converts the video to 9:16 (1080x1920).
- Preview and download; final approval and Instagram upload remain manual.

**Important:** Claude does not visually inspect the footage in this MVP. It must not be treated as having checked the video's scenes or campaign compliance. Review the rendered video yourself before approval.

## Required environment variables
Set these in the hosting provider's secret/environment settings. Never commit API keys or passwords to GitHub.

- `APP_PASSWORD`: a strong private app password.
- `SECRET_KEY`: a long random secret used to sign login sessions.
- `ANTHROPIC_API_KEY`: your Claude API key.
- `DATA_DIR`: optional; defaults to `./data`. For persistent hosting storage, point this to the mounted disk path (for example `/var/data`).
- `CLAUDE_MODEL`: optional model name; defaults to `claude-3-5-haiku-latest`.

## Run locally
1. Install Python 3.12 and FFmpeg.
2. Install dependencies: `pip install -r requirements.txt`.
3. Set `APP_PASSWORD`, `SECRET_KEY`, and optionally `ANTHROPIC_API_KEY`.
4. Run: `python app.py`.
5. Open `http://localhost:10000`.

## Deploy
Use a Docker-capable host. Build from this repository using the included Dockerfile and start command. Configure the environment variables above in the host dashboard and attach persistent storage mounted at `/var/data`. A free host may sleep or have ephemeral storage; reliable 24/7 availability and persistent video files may require a paid plan. Do not deploy publicly without setting a strong `APP_PASSWORD` and `SECRET_KEY`.
