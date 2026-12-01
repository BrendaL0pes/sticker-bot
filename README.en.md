# sticker-bot

[![Ler em português](https://img.shields.io/badge/Read-Portugu%C3%AAs-green)](README.md)

FastAPI bot for the WhatsApp Cloud API. It receives images and videos, removes
backgrounds from still images with `rembg`, converts GIFs and short videos into
animated WebP stickers with FFmpeg, and sends the sticker back. Add the caption
`!texto your text` to place text on the sticker.

## Requirements

- Python and this project's virtual environment.
- FFmpeg **and FFprobe** installed and available on `PATH`.
- `cloudflared` to expose the local server while testing with Meta.
- WhatsApp Cloud API credentials.

Check the executables:

```powershell
ffmpeg -version
ffprobe -version
& "C:\DEV\cloudflared\cloudflared.exe.exe" --version
```

The executable name `cloudflared.exe.exe` matches the file provided in
`C:\DEV\cloudflared`.

## Installation and configuration

From the project folder in PowerShell:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Fill in `.env` locally. Never share secret values in chat:

- `VERIFY_TOKEN`: a value you choose and also enter in Meta's webhook settings.
- `APP_SECRET`: App Secret in Meta App Dashboard > App settings > Basic.
- `WHATSAPP_TOKEN`: WhatsApp Cloud API access token.
- `PHONE_NUMBER_ID`: phone number ID from WhatsApp Manager.
- `GRAPH_API_VERSION`: Graph API version enabled for the app.
- `FFMPEG_PATH`: `ffmpeg` if it is on `PATH`; otherwise, the full path to
  `ffmpeg.exe`. `ffprobe.exe` must be in the same folder.
- Keep `LOG_PAYLOADS=false` outside local debugging; payloads contain personal
  data.

The first `rembg` run may download an AI model and take longer. Try it before
relying on the bot.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Automated tests mock Meta's API and do not send real messages.

## Run the bot and tunnel

Open two terminals in the project folder.

Terminal 1 — server:

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

If port 8000 is already in use, use 8001 here and in the tunnel command below.

Check `http://127.0.0.1:8000/health` locally; it should return
`{"status":"ok"}`.

Terminal 2 — Quick Tunnel:

```powershell
& "C:\DEV\cloudflared\cloudflared.exe.exe" tunnel --url http://127.0.0.1:8000
```

Keep both terminals open. Copy the HTTPS `trycloudflare.com` URL printed by
`cloudflared`. This temporary URL may change when the tunnel restarts.

## Register the webhook with Meta

In the app dashboard, under WhatsApp Webhooks:

1. Callback URL: `<tunnel HTTPS URL>/webhook`.
2. Verify token: the same `VERIFY_TOKEN` value from `.env`.
3. Verify and save the URL.
4. Subscribe to the `messages` field.

After Meta validates the callback, the server terminal should show a
`GET /webhook` with status 200. The `hello_world` message status event can help
confirm that callbacks are arriving.

## Use the stickers

- Send an image to the test number. The bot attempts to remove its background
  and replies with a static WebP sticker.
- Send a GIF or video up to 10 seconds long. The bot converts it to animated
  WebP, reducing frames, resolution, and quality as needed to stay below 500 KB.
- To add text, send an image/GIF/video with the caption `!texto your text`, for
  example `!texto good morning`.
- Input files are limited to 20 MB and text to 200 characters. Sending only
  `!texto` explains how to use it with media.

The bot does not remove the background from every frame of an animation;
background removal is applied to still images. Quick Tunnel is for development
and testing, not permanent hosting.

## Before production

The webhook uses FastAPI `BackgroundTasks`, which is not a persistent queue. A
process restart can lose a pending task; use a durable queue and persistent
idempotency before handling significant volume or going to production. The
Cloud API also requires valid credentials and may enforce policies or customer
service windows for messages sent by the bot.

If no messages arrive, check that the server and `cloudflared` are running, the
current tunnel URL is registered, `messages` is subscribed, and the signature
and `.env` tokens match Meta's configuration. Check both terminals' logs; never
share `.env` or tokens in messages.
