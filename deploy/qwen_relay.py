"""Internal OpenAI-compatible endpoint for Qwen4 via OpenRouter."""
import asyncio
import json
import secrets
from pathlib import Path

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import StreamingResponse

app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None)
MODEL = "qwen/qwen4-35b-a3b"
UPSTREAM = "https://openrouter.ai/api/v1/chat/completions"
API_KEY = Path("/relay/openrouter_key").read_text().strip()
if not API_KEY:
    raise RuntimeError("Missing OpenRouter credential")
TOKEN = Path("/relay/token").read_bytes().strip()
slots = asyncio.Semaphore(4)


def authorize(request):
    header = request.headers.get("authorization", "").encode()
    if not TOKEN or not secrets.compare_digest(header, b"Bearer " + TOKEN):
        raise HTTPException(401, "Invalid bearer token")


@app.get("/v1/models")
async def models(request: Request):
    authorize(request)
    return {"object": "list", "data": [
        {"id": MODEL, "object": "model", "owned_by": "xinshi", "created": 0}
    ]}


def rename(data):
    data["model"] = MODEL
    return data


@app.post("/v1/chat/completions")
async def chat(request: Request):
    authorize(request)
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > 8 * 1024 * 1024:
            raise HTTPException(413, "Request exceeds 8 MiB")
    try:
        payload = json.loads(body)
    except (ValueError, RecursionError):
        raise HTTPException(400, "Invalid JSON")
    if not isinstance(payload, dict) or payload.get("model") != MODEL:
        raise HTTPException(400, "Unsupported model")
    # Keep model selection and billing under relay control.
    if payload.keys() & {"models", "route", "provider", "plugins", "preset"}:
        raise HTTPException(400, "Unsupported routing options")
    if slots.locked():
        raise HTTPException(429, "Worker busy")
    await slots.acquire()
    client = httpx.AsyncClient(timeout=300, trust_env=False)
    streaming = False

    async def events():
        try:
            async for line in response.aiter_lines():
                if line.startswith("data:"):
                    value = line[5:].strip()
                    if value == "[DONE]":
                        yield "data: [DONE]\n\n"
                        return
                    yield "data: " + json.dumps(rename(json.loads(value))) + "\n\n"
        finally:
            slots.release()
            await client.aclose()

    try:
        req = client.build_request(
            "POST", UPSTREAM, json=payload, headers={"Authorization": "Bearer " + API_KEY}
        )
        response = await client.send(req, stream=True)
        if response.is_error:
            raise HTTPException(response.status_code, "Worker rejected request")
        if payload.get("stream"):
            streaming = True
            return StreamingResponse(events(), media_type="text/event-stream")
        await response.aread()
        return rename(response.json())
    except (httpx.HTTPError, ValueError):
        raise HTTPException(502, "Worker unavailable")
    finally:
        if not streaming:
            slots.release()
            await client.aclose()
