"""Branded HTML/JSON responses for direct browser visits to the backend API."""

from __future__ import annotations

import html
import os

from fastapi import Request
from fastapi.responses import HTMLResponse, JSONResponse

DEFAULT_APP_URL = "https://app.audioreconstruction.dev"


def app_url() -> str:
    for origin in os.getenv("ALLOWED_ORIGINS", "").split(","):
        candidate = origin.strip()
        if candidate.startswith(("https://", "http://")):
            return candidate
    return DEFAULT_APP_URL


def wants_html(request: Request) -> bool:
    accept = request.headers.get("accept", "").lower()
    return "text/html" in accept


def render_restricted_html(status_code: int, target_url: str, host: str) -> str:
    label = "RESTRICTED" if status_code == 403 else "NOT FOUND"
    safe_url = html.escape(target_url, quote=True)
    safe_host = html.escape(host or "api.audioreconstruction.dev")
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <meta name="robots" content="noindex, nofollow" />
  <title>{status_code} · Audioreconstruction API</title>
  <style>
    :root {{
      color-scheme: dark light;
      --ground: #07080a;
      --card: #0c0d10;
      --surface: #111317;
      --ink: #f4f4f6;
      --muted: #969ba6;
      --ring: #e5951a;
      --destructive: #e05a47;
      --destructive-tint: #f28b7d;
      --border: rgba(255, 255, 255, 0.085);
      --aurora: rgba(91, 39, 176, 0.16);
      --ember: rgba(217, 78, 31, 0.10);
    }}

    @media (prefers-color-scheme: light) {{
      :root {{
        --ground: #f6f4ef;
        --card: #fdfcf9;
        --surface: #ece9e1;
        --ink: #0f1115;
        --muted: #4f5561;
        --ring: #b8660a;
        --destructive: #c43d2b;
        --destructive-tint: #c43d2b;
        --border: rgba(15, 17, 21, 0.11);
        --aurora: rgba(91, 39, 176, 0.06);
        --ember: rgba(217, 78, 31, 0.05);
      }}
    }}

    * {{
      box-sizing: border-box;
      margin: 0;
      padding: 0;
    }}

    html, body {{
      min-height: 100%;
      background-color: var(--ground);
      color: var(--ink);
      font-family: "Geist", system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      font-size: 16px;
      line-height: 1.625;
      -webkit-font-smoothing: antialiased;
    }}

    body {{
      min-height: 100dvh;
      display: grid;
      place-items: center;
      padding: 20px;
      background-image:
        radial-gradient(640px 280px at 50% -10%, var(--aurora), transparent 70%),
        radial-gradient(480px 220px at 60% 0%, var(--ember), transparent 75%);
    }}

    main {{
      width: 100%;
      max-width: 460px;
      background-color: var(--card);
      border: 1px solid var(--border);
      border-radius: 0.7rem;
      padding: 28px;
    }}

    .meta {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      margin-bottom: 20px;
      font-family: "Geist Mono", ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 0.75rem;
      line-height: 1.4;
      font-variant-numeric: tabular-nums;
      color: var(--muted);
    }}

    .badge {{
      display: inline-flex;
      align-items: center;
      gap: 7px;
      padding: 3px 9px;
      border-radius: 9999px;
      border: 1px solid var(--border);
      background-color: var(--surface);
      color: var(--destructive-tint);
      letter-spacing: 0.04em;
    }}

    .dot {{
      width: 6px;
      height: 6px;
      border-radius: 9999px;
      background-color: var(--destructive);
    }}

    h1 {{
      font-family: "Almarai", "Geist", system-ui, sans-serif;
      font-size: 1.875rem;
      font-weight: 700;
      line-height: 1.06;
      letter-spacing: -0.025em;
      margin-bottom: 12px;
    }}

    p {{
      color: var(--muted);
      font-size: 0.95rem;
      margin-bottom: 24px;
    }}

    code {{
      font-family: "Geist Mono", ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 0.85em;
      color: var(--ink);
    }}

    .actions {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      flex-wrap: wrap;
      padding-top: 18px;
      border-top: 1px solid var(--border);
    }}

    .cta {{
      display: inline-flex;
      align-items: center;
      justify-content: center;
      height: 40px;
      padding: 0 20px;
      border-radius: 0.425rem;
      background-color: var(--ink);
      color: var(--ground);
      font-size: 0.875rem;
      font-weight: 600;
      text-decoration: none;
      transition: background-color 150ms ease;
    }}

    .cta:hover {{
      background-color: color-mix(in srgb, var(--ink) 90%, transparent);
    }}

    .cta:focus-visible {{
      outline: 2px solid var(--ring);
      outline-offset: 2px;
    }}

    .host {{
      font-family: "Geist Mono", ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 0.75rem;
      font-variant-numeric: tabular-nums;
      color: var(--muted);
    }}
  </style>
</head>
<body>
  <main>
    <div class="meta">
      <span>AUDIORECONSTRUCTION · API</span>
      <span class="badge"><span class="dot" aria-hidden="true"></span>{status_code} · {label}</span>
    </div>
    <h1>You aren't allowed here.</h1>
    <p>
      This is the backend API service for <code>audioreconstruction</code>.
      Open the web app to reconstruct audio.
    </p>
    <div class="actions">
      <a class="cta" href="{safe_url}">Open audioreconstruction</a>
      <span class="host">{safe_host}</span>
    </div>
  </main>
</body>
</html>
"""


def restricted_response(request: Request, status_code: int = 403):
    headers = {"Cache-Control": "private, no-store"}
    if wants_html(request):
        host = request.headers.get("host") or request.url.hostname or ""
        return HTMLResponse(
            content=render_restricted_html(status_code, app_url(), host),
            status_code=status_code,
            headers=headers,
        )
    code = "forbidden" if status_code == 403 else "not_found"
    return JSONResponse(
        {
            "error": {
                "code": code,
                "message": "You aren't allowed here. This is the backend API service for audioreconstruction.",
            }
        },
        status_code=status_code,
        headers=headers,
    )
