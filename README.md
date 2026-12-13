# AI Social Studio

Send photos to a Telegram bot and get back a ready-to-post vertical video: the
images are analysed and enhanced with AI, a caption/hook/CTA/hashtags are
written, music is picked, FFmpeg renders a 1080×1920 video, and after you review
it in the dashboard it is published to TikTok and a Facebook Page.

```
Telegram ──► FastAPI (bot + API) ──► Redis queue (ARQ) ──► Worker
                 │                                           │
                 │        download → Gemini analysis → AI image enhancement
                 │        → caption & hashtags → music → FFmpeg 9:16 render
                 ▼                                           ▼
           React dashboard ◄── WebSocket live updates ── PostgreSQL + storage/
                 │
                 └── Review & publish ──► TikTok Content Posting API
                                       └► Facebook Graph API (Reels)
```

| Service   | URL                                  |
|-----------|--------------------------------------|
| Dashboard | http://localhost:3000                |
| API       | http://localhost:8000 (docs at `/docs`) |

---


## Algorithm — Telegram photo → published Reel

1. User sends photo(s) to the Telegram bot.
2. FastAPI accepts the update, stores media under `storage/`, enqueues an ARQ job on Redis.
3. Worker pipeline: download → Gemini analysis → AI image enhancement → caption/hook/CTA/hashtags → pick music → FFmpeg 1080×1920 render.
4. Dashboard gets WebSocket status; human reviews the draft.
5. On approve: publish via TikTok Content Posting API and/or Facebook Graph (Reels).

## 1. Quick start with Docker

Requirements: Docker Desktop.

```bash
cp backend/.env.example backend/.env
# Edit backend/.env: set SECRET_KEY, ADMIN_EMAIL, ADMIN_PASSWORD at minimum.
docker compose up --build
```

Open http://localhost:3000 and sign in with `ADMIN_EMAIL` / `ADMIN_PASSWORD`.

Compose starts `postgres`, `redis`, `backend` (runs `alembic upgrade head`, then
the API and the Telegram bot), `worker` (ARQ) and `frontend` (nginx serving the
dashboard and proxying `/api` + WebSocket to the backend). Rendered files land in
`./storage`, music is read from `./assets/audio`.

Useful commands:

```bash
docker compose logs -f backend worker     # follow logs
docker compose restart backend worker     # after editing backend/.env
docker compose down                       # stop (data is kept in volumes)
docker compose down -v                    # stop and DELETE the database
```

## 2. Local development (without Docker)

Requirements: Python 3.12, Node 20+, PostgreSQL 14+, Redis 6+, FFmpeg.

```bash
# macOS
brew install python@3.12 node postgresql@16 redis ffmpeg
brew services start postgresql@16 && brew services start redis
createuser -s studio && createdb -O studio ai_social_studio
```

Backend:

```bash
cd backend
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env            # then edit it
# DATABASE_URL=postgresql+asyncpg://studio@localhost:5432/ai_social_studio
.venv/bin/alembic upgrade head
.venv/bin/uvicorn app.main:app --reload --port 8000
```

Worker (second terminal):

```bash
cd backend
.venv/bin/arq app.workers.settings.WorkerSettings
```

Dashboard (third terminal):

```bash
cd frontend
npm install
npm run dev                     # http://localhost:3000, proxies /api to :8000
```

### Try it without any API keys

Set `MOCK_EXTERNAL_APIS=true` in `backend/.env` and restart the backend and
worker. Gemini, TikTok and Facebook are then simulated: everything is clearly
labelled **MOCK** in the dashboard and in the database (`is_mock`), and nothing
is posted anywhere. Upload images from **Jobs → New job** to run the full
pipeline. FFmpeg rendering is always real. Set it back to `false` before
connecting real accounts.

---

## 3. Connecting the APIs

After each change to `backend/.env`, restart the backend **and** the worker.
**Social Accounts** in the dashboard shows the status of every integration and
has a **Test connection** button for each.

### 3.1 Telegram bot

1. In Telegram, open [@BotFather](https://t.me/BotFather) and send `/newbot`.
2. Choose a display name and a username ending in `bot`.
3. BotFather replies with a token like `123456789:AAH...`. Put it in
   `TELEGRAM_BOT_TOKEN`.
4. Restart the backend. **Logs** shows `Telegram bot @yourbot started (polling)`.
5. Open your bot and send `/start`. The reply contains your numeric user ID.
6. Lock the bot to yourself (recommended): `TELEGRAM_ALLOWED_USER_IDS=123456789`
   (comma-separate several IDs). Leave empty to allow anyone.
7. Optional, in BotFather: `/setcommands` and paste:
   ```
   start - Welcome and your chat id
   status - System and integration status
   jobs - Your recent jobs
   latest - Latest job with action buttons
   retry - Retry a failed job
   publish - Publish a ready job
   cancel - Cancel a job
   photo - How to send images
   help - List all commands
   ```

Send several photos (as photos or as files). Everything you send within
`ALBUM_WINDOW_SECONDS` (2.5 s) becomes **one** job, even 20 photos that Telegram
splits into two albums of 10.

**Polling vs webhook.** `TELEGRAM_MODE=polling` works everywhere including your
laptop. On a public HTTPS server you can use:

```
TELEGRAM_MODE=webhook
TELEGRAM_WEBHOOK_URL=https://your-domain.com/api/v1/telegram/webhook
TELEGRAM_WEBHOOK_SECRET=<random string>
```

The backend registers the webhook on startup and verifies the secret header.

### 3.2 Google Gemini (analysis, captions, image enhancement)

1. Go to [Google AI Studio → API keys](https://aistudio.google.com/apikey) and
   sign in.
2. **Create API key** (pick or create a Google Cloud project).
3. Put it in `GEMINI_API_KEY`.
4. Models (defaults): `GEMINI_MODEL=gemini-3.5-flash` for analysis and captions,
   `GEMINI_IMAGE_MODEL=gemini-3.1-flash-image` for image enhancement.
5. **AI** page → **Test connection** should show the model as connected.

Image generation models usually need billing enabled on the Google Cloud
project; the free tier has low rate limits. If enhancement fails you can set
`IMAGE_PROVIDER=local` (Pillow-only sharpening and colour correction, no AI) or
switch provider in **Settings → AI**.

Optional alternative image providers:

- **Fal.ai**: create a key at https://fal.ai/dashboard/keys, then set
  `FAL_API_KEY` and `IMAGE_PROVIDER=fal` (model `FAL_MODEL`).
- **Replicate**: create a token at https://replicate.com/account/api-tokens, then
  set `REPLICATE_API_TOKEN` and `IMAGE_PROVIDER=replicate` (model
  `REPLICATE_MODEL`).

### 3.3 TikTok (Content Posting API)

TikTok only accepts **HTTPS** redirect URIs, so locally you need a tunnel to the
API on port 8000:

```bash
brew install cloudflared
cloudflared tunnel --url http://localhost:8000
# prints https://something.trycloudflare.com
# or: ngrok http 8000
```

1. Go to https://developers.tiktok.com, log in, then **Manage apps → Connect an
   app**.
2. Fill in the basic info: icon, name, category, description, Terms of Service
   URL and Privacy Policy URL. Under **Platforms**, choose **Web** and enter your
   website URL.
3. **Add products**:
   - **Login Kit**. Set the Redirect URI to
     `https://<your-tunnel>/api/v1/social/tiktok/callback`.
   - **Content Posting API**. Turn on **Direct Post**.
4. **Scopes**: add `user.info.basic`, `user.info.profile`, `video.upload` and
   `video.publish`.
5. Copy the credentials into `backend/.env`:
   ```
   TIKTOK_CLIENT_ID=<Client key>
   TIKTOK_CLIENT_SECRET=<Client secret>
   TIKTOK_REDIRECT_URI=https://<your-tunnel>/api/v1/social/tiktok/callback
   ```
   The redirect URI must match the one in the TikTok portal exactly.
6. **Sandbox** (testing before review): in the app, create a Sandbox, add your
   TikTok account under **Target users**, and use the sandbox's client key and
   secret.
7. Restart the backend. In the dashboard: **Social Accounts → TikTok → Connect**,
   approve in TikTok, and you are sent back to the dashboard as connected.

**Privacy and audit.** Until TikTok audits your app, every post is forced to
**private** (`TIKTOK_PRIVACY_LEVEL=SELF_ONLY`) and daily limits are low. To post
publicly, submit the app for review in the developer portal, then change the
privacy level in **Settings → Automation**. `TIKTOK_POST_MODE=inbox` sends the
video to your TikTok inbox as a draft instead of posting it.

Free trycloudflare URLs change on every restart. When yours changes, update both
the TikTok portal and `TIKTOK_REDIRECT_URI`. A named Cloudflare tunnel or paid
ngrok domain avoids this.

### 3.4 Facebook Page (Graph API, Reels)

You need a Facebook **Page** that you administer (personal profiles can't be
posted to via the API).

**Option A: OAuth from the dashboard (recommended)**

1. Go to https://developers.facebook.com/apps, then **Create app**. Choose the use
   case **Manage everything on your Page** (or app type **Business**).
2. Add the **Facebook Login for Business** product. Under **Settings**, add the
   Valid OAuth Redirect URI
   `http://localhost:8000/api/v1/social/facebook/callback`.
   If Meta rejects plain-HTTP localhost, use your HTTPS tunnel URL instead and set
   the same value in `FACEBOOK_REDIRECT_URI`.
3. Under **Permissions**, add `pages_show_list`, `pages_read_engagement` and
   `pages_manage_posts`.
4. **App settings → Basic**: copy the App ID and App secret:
   ```
   FACEBOOK_APP_ID=...
   FACEBOOK_APP_SECRET=...
   FACEBOOK_REDIRECT_URI=http://localhost:8000/api/v1/social/facebook/callback
   ```
5. Restart the backend. In the dashboard: **Social Accounts → Facebook → Connect**,
   then select your Page(s) in the Facebook dialog. The backend exchanges the
   login for a long-lived token and stores one Page token per Page (encrypted).
   Pick the Page to publish to with **Use for publishing**.

While the app is in **Development** mode this works for people who have a role on
the app (admin, developer or tester) and are admins of the Page. Posting to Pages
of other people requires Meta **App Review** and **Business Verification**.

**Option B: manual Page token (no OAuth)**

1. Open the [Graph API Explorer](https://developers.facebook.com/tools/explorer/),
   select your app, and add the three permissions above. Then **Generate Access
   Token**.
2. In the [Access Token Debugger](https://developers.facebook.com/tools/debug/accesstoken/),
   paste the token and click **Extend Access Token** to get a long-lived user
   token.
3. Back in the Explorer, call `GET /me/accounts` with the long-lived token. Copy
   your Page's `id` and `access_token`. A Page token obtained this way does not
   expire.
4. Set:
   ```
   FACEBOOK_PAGE_ID=<page id>
   FACEBOOK_PAGE_ACCESS_TOKEN=<page access token>
   ```

`FACEBOOK_PUBLISH_MODE=reels` publishes as a Reel (best for 9:16); `video` posts
a regular Page video.

---

## 4. Music library

Put audio files (`.mp3 .m4a .aac .wav .ogg`) in `assets/audio/<Mood>/`. The
moods are Luxury, Travel, Energetic, Cinematic, Chill, Fashion, Business,
Arabic, Trending and Dramatic. Files are registered on startup, or with
**Music → Scan assets/audio**, or by uploading from the Music page. The AI
suggests a mood per job and the worker picks a matching track; you can change it
on the job page. Only use music you have the rights to publish.

## 5. Everyday workflow

1. Send photos to the bot (or upload in **Jobs → New job**).
2. The bot replies with the job number; the dashboard shows live progress.
3. When the job is **Ready for review**, the bot sends the video and caption.
4. In the dashboard: edit the caption and hashtags, swap the music, regenerate
   images or re-render, then **Publish**. Choose platforms and confirm.
5. Each platform's real API result is shown. A job becomes **Published**,
   **Partially published** (one platform failed) or **Failed**. Failed platforms
   can be retried individually. Nothing is ever shown as published unless the
   platform API confirmed it.

Everything that happens is in **Logs** (filter by service, level, job or date)
and in each job's log panel. Prompts used for analysis and captions are editable
and versioned under **Prompts**; runtime options (models, video timing,
automation, default platforms) live in **Settings** and override `.env`
defaults.

## 6. Tests

```bash
cd backend
.venv/bin/pytest -q
```

The suite uses an isolated SQLite database and a temp storage folder; it needs no
Postgres, Redis or API keys. It covers album batching, job creation and
numbering, storage, AI JSON parsing, caption and hashtag normalisation, FFmpeg
command generation (plus a real render when FFmpeg is installed), publishing
status (including partial publishing and no-fake-success), retries and logging.

---

## 7. Troubleshooting

**Dashboard says "Offline" / no live updates.** The WebSocket at `/api/v1/ws`
needs the backend running and Redis reachable. Check `redis-cli ping`. Behind
your own reverse proxy, forward the `Upgrade` and `Connection` headers (see
`frontend/nginx.conf`).

**Jobs stay "Queued".** The worker isn't running or uses a different Redis.
Start `arq app.workers.settings.WorkerSettings` with the same `REDIS_URL` as the
backend. In Docker: `docker compose logs worker`.

**Startup error "Did you run alembic upgrade head?"** The database schema is
missing. Run `.venv/bin/alembic upgrade head` from `backend/` (Docker does this
automatically).

**Postgres: `role "..." does not exist` / connection refused.** Check
`DATABASE_URL` (user, password, host, port, database). Locally:
`psql "postgresql://studio@localhost:5432/ai_social_studio" -c 'select 1'`.

**Can't sign in.** The admin user is created only on first start, from
`ADMIN_EMAIL` / `ADMIN_PASSWORD`. Changing them later does nothing; use
**Settings → Account** to change the password. For a full reset, run
`docker compose down -v` (deletes all data).

**Telegram bot doesn't answer.**
- Check that `TELEGRAM_BOT_TOKEN` is correct and that `RUN_TELEGRAM_BOT` isn't
  `false`. Look for `telegram.start_failed` in Logs.
- Only one process may poll a bot token. Stop other copies of the backend
  (another laptop, an old container). Telegram then reports a `Conflict` error.
- If `TELEGRAM_ALLOWED_USER_IDS` is set, your ID must be in it.
- Webhook mode needs a public HTTPS URL. **Social Accounts → Telegram → Test
  connection** shows the registered webhook and pending updates.
- Telegram bots can download files up to 20 MB and upload up to 50 MB. Larger
  videos are still available in the dashboard.

**Gemini errors.**
- `NOT CONFIGURED`: `GEMINI_API_KEY` is empty.
- `401/403`: the key is invalid or the API isn't enabled for the project.
- `503 high demand` / `429` rate limit: each model is retried with backoff up to
  `MAX_RETRIES`, then the next model in `GEMINI_FALLBACK_MODELS` (**Settings →
  AI → Fallback text models**) is tried. The step fails only if every model is
  unavailable; press **Retry** later, add more fallback models, or enable billing
  for higher limits.
- `404 model not found`: the model name in Settings/.env isn't available to your
  key.
- Image enhancement failing: set `IMAGE_PROVIDER=local` or disable enhancement.

**TikTok.**
- `redirect_uri` mismatch: the URI in `.env` and in the TikTok portal must be
  identical, including `https://` and the path.
- `scope_not_authorized`: add the scope to the app (or sandbox), then reconnect.
- `unaudited_client_can_only_post_to_private_accounts`: keep
  `TIKTOK_PRIVACY_LEVEL=SELF_ONLY` until your app passes the audit.
- Token expired: tokens refresh automatically. If refreshing fails the account
  shows **Expired**; click **Reconnect**.

**Facebook.**
- `(#200) permissions error`: the token lacks `pages_manage_posts`, or you aren't
  an admin of the Page, or the app is in development mode and you have no app
  role.
- `Invalid OAuth access token`: the token expired or was revoked. Reconnect, or
  generate a new Page token (option B).
- No Pages after connecting: in the Facebook dialog, use **Edit settings** and
  tick the Page.

**FFmpeg.** `ffmpeg -version` must work in the same shell as the worker (or set
`FFMPEG_PATH` / `FFPROBE_PATH`). Render errors show the FFmpeg stderr on the job
page under **Video**.

**Changed SECRET_KEY.** Stored OAuth tokens are encrypted with a key derived from
`SECRET_KEY`. After changing it, reconnect TikTok and Facebook, and sign in
again.

---

## 8. Why ARQ for the job queue

The whole backend is async (FastAPI, SQLAlchemy async, httpx, google-genai,
python-telegram-bot). ARQ runs native `async` functions on Redis, so the worker
reuses the same services as the API with no sync/async bridging. It also gives
retries, timeouts, cron (temp-file cleanup) and job results with very little
setup. Celery would need sync wrappers or event loop juggling for the same code,
and RQ is sync-only.

## 9. Project layout

```
backend/
  app/
    api/v1/            REST endpoints + WebSocket
    core/              errors, retry, security, crypto, logging
    models/            SQLAlchemy models (16 tables)
    schemas/           Pydantic request/response models
    services/          ai/, image/, video/, music/, publishing/, telegram/,
                       storage/, jobs/, logging/, events, settings, status
    workers/           ARQ tasks (pipeline, publishing, regenerate, re-render)
  migrations/          Alembic
  tests/
frontend/
  src/
    pages/<Page>/      Page.jsx + Page.css + sections/<Section>/
    components/        shared UI (Button, Modal, JobCard, LogTable, ...)
    layouts/ routes/ services/ stores/ hooks/ data/ styles/
assets/audio/<Mood>/   music library
storage/               uploaded, processed and rendered media (local backend)
docker-compose.yml
```

## 10. Known limitations

- `STORAGE_BACKEND=s3` is an interface stub; only local storage is implemented.
- Fal.ai and Replicate request/response formats depend on the chosen model. The
  defaults were written against those models' documented inputs but haven't been
  tested with live keys.
- Unaudited TikTok apps can only post privately (`SELF_ONLY`).
- Telegram limits: bots download ≤ 20 MB per file and upload ≤ 50 MB.
- The Telegram bot runs inside the API process, so run exactly one backend
  instance (workers can scale).
- The Prompt tester runs the saved prompt version; save edits before testing.
