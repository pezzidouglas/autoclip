# AutoClip

A local-first AI clipper. Paste a YouTube or Bilibili URL, or drop a local video. AutoClip transcribes the footage, scores moments for short-form potential, titles each clip, then uses FFmpeg to cut vertical **9:16** shorts with burned-in captions for TikTok, Reels, and YouTube Shorts.

Footage stays on the machine. There is no SaaS credit system and no monthly minute cap.

This repository is **original software**. It is inspired by [zhouxiaoka/autoclip](https://github.com/zhouxiaoka/autoclip) (Hangzhou, MIT License) and by Nav Toor's August 2026 write-up on a local AutoClip-style workflow. **No source from that project is vendored or copied here.** See [LICENSE](LICENSE).

## What you get

- FastAPI backend at [http://localhost:8000](http://localhost:8000) with OpenAPI at [http://localhost:8000/docs](http://localhost:8000/docs)
- React + TypeScript UI at [http://localhost:3000](http://localhost:3000)
- Celery + Redis job queue
- SQLite project store
- yt-dlp ingest for public YouTube / Bilibili links
- Local file upload
- Transcript from downloaded subtitles (or OpenAI Whisper if you set an OpenAI key)
- Heuristic viral scoring that works **without** an LLM, plus optional refinement via OpenAI, Gemini, Qwen (DashScope), or SiliconFlow
- FFmpeg export: cut + 9:16 center crop + captions
- WebSocket progress (`/api/projects/{id}/live`) and HTTP polling
- Settings page that stores the provider and key in local SQLite (never in git)

## How this differs from OpusClip

| | AutoClip (this repo) | OpusClip |
| --- | --- | --- |
| Where footage lives | Your disk / Docker volume | Their cloud |
| Pricing model | Bring your own optional LLM key | Hosted credits / plans |
| Minute caps | None | Plan-limited |
| Vendor lock-in | Swap OpenAI / Gemini / Qwen / SiliconFlow, or use none | Single hosted stack |
| Upload / publish | You download files and post them yourself | Hosted export and publishing features |
| Account login to Bilibili | Not in this MVP (public URLs only) | N/A |

OpusClip is a hosted editor. This is a studio you run.

## Slim pipeline (on purpose)

zhouxiaoka/autoclip is a large product: Tauri desktop, collection playlists, Bilibili account login, a planned visual subtitle editor, and a six-step file tree. Those extras are not required to ship a working clipper.

This MVP is one Celery job:

**ingest → transcript / subtitles → outline + viral scoring → title → FFmpeg cut / captions / 9:16 → downloadable files**

Skipped on purpose: Bilibili account login, Bilibili upload, visual subtitle editor, collection playlists, desktop wrappers.

## Run with Docker

You need Docker and Docker Compose.

```bash
git clone https://github.com/pezzidouglas/autoclip.git
cd autoclip
cp .env.example .env   # optional — defaults work without keys
docker compose up --build
```

Then open:

- UI: http://localhost:3000
- API docs: http://localhost:8000/docs

Leave `LLM_PROVIDER=none` to score clips with the built-in heuristic. Add a key in the Settings page (or `.env`) when you want an LLM to refine titles and scores.

## Run locally

Requirements: Python 3.11+, Node 20+, Redis, FFmpeg.

```bash
cp .env.example .env
# start Redis, e.g. `redis-server` or `docker run -p 6379:6379 redis:7-alpine`

cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export PYTHONPATH=.
uvicorn app.main:app --reload --port 8000
```

In another terminal:

```bash
cd backend
source .venv/bin/activate
export PYTHONPATH=.
celery -A app.worker.celery_app worker --loglevel=info
```

Frontend:

```bash
cd frontend
npm install
npm run dev
```

The Vite dev server is on port 3000 and proxies `/api` to the backend.

If Redis is down, the API still creates the project and runs the job on a background thread so you can see status. Use Celery in Docker or when you want a durable queue.

## Settings and secrets

- Copy `.env.example` → `.env` for process defaults.
- The Settings page writes provider, model, clip limits, and API key into SQLite under `data/`.
- Keys are masked when read back. `.env` and `data/` are gitignored.
- Never commit API keys.

Supported `LLM_PROVIDER` values: `none`, `openai`, `gemini`, `qwen`, `siliconflow`.

## Tests

Scoring and clip-boundary logic are unit-tested with a mock LLM client — no live vendor calls.

```bash
cd backend
pip install -r requirements.txt
PYTHONPATH=. pytest
```

The FFmpeg test synthesizes a few seconds of color + tone, exports a 1080×1920 clip, and checks the file with ffprobe.

## Project layout

```text
backend/app/            FastAPI, SQLAlchemy, pipeline, Celery worker
backend/tests/          scoring, captions, ingest hosts, FFmpeg export
frontend/src/            React + TypeScript UI
docker-compose.yml       redis + api + worker + web
```

Rendered shorts land in `data/projects/<id>/clips/` (Docker volume `autoclip-data`).

## Credits

- [zhouxiaoka/autoclip](https://github.com/zhouxiaoka/autoclip) by zhouxiaoka (Hangzhou), MIT License — the public project that defined this product shape. This repo does not include that source.
- Nav Toor, August 2026 post on a local AutoClip-style alternative to hosted clippers.
- [yt-dlp](https://github.com/yt-dlp/yt-dlp), [FFmpeg](https://ffmpeg.org/), FastAPI, Celery, React.

## License

MIT. See [LICENSE](LICENSE).
