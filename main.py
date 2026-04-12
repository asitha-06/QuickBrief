from dotenv import load_dotenv
import os

load_dotenv(dotenv_path=os.path.join(os.path.dirname(__file__), '..', '.env'))

from fastapi import FastAPI, Request, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from authlib.integrations.starlette_client import OAuth
from starlette.middleware.sessions import SessionMiddleware
from contextlib import asynccontextmanager

from backend.fetchers.email_fetcher import fetch_emails_for_user
from backend.nlp.classifier import classify_all
from backend.fetchers.whatsapp_store import (
    load_demo_data, get_whatsapp_messages,
    mark_whatsapp_read, save_whatsapp_message
)
from backend.database import (
    init_db,
    get_or_create_user_by_email, get_user_by_id,
    save_tag, get_tags, delete_tag, update_tag,
    get_all_keywords_flat, get_tags_for_message,
    mark_email_read, get_read_emails,
    pin_important_email, get_pinned_email_ids, unpin_email,
    update_user_profile, get_user_by_whatsapp,
    save_user_token, load_user_token,
)
from pydantic import BaseModel
from typing import List, Optional
import json, traceback, hmac, hashlib


# ── Startup / shutdown ────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(lifespan=lifespan)

# ── Session secret must be set in .env — no insecure fallback ─
_secret_key = os.getenv("SECRET_KEY")
if not _secret_key:
    raise RuntimeError("SECRET_KEY environment variable is not set. Refusing to start.")

# ── Allowed origins from env so the app works beyond localhost ─
_allowed_origins = os.getenv("ALLOWED_ORIGINS", "http://127.0.0.1:8080").split(",")

app.add_middleware(
    SessionMiddleware,
    secret_key=_secret_key,
    same_site="lax",
    https_only=False,
    max_age=86400,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in _allowed_origins],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

oauth = OAuth()
oauth.register(
    name='google',
    client_id=os.getenv("GOOGLE_CLIENT_ID"),
    client_secret=os.getenv("GOOGLE_CLIENT_SECRET"),
    server_metadata_url='https://accounts.google.com/.well-known/openid-configuration',
    client_kwargs={
        'scope': 'openid email profile https://www.googleapis.com/auth/gmail.readonly',
        'access_type': 'offline',
        'prompt': 'consent',
    }
)

WA_VERIFY_TOKEN = os.getenv("WA_VERIFY_TOKEN", "quickbrief_wa_token")
WA_APP_SECRET   = os.getenv("WA_APP_SECRET", "")


# ── Pydantic models ───────────────────────────────────────────

class MarkReadBody(BaseModel):
    email_id: str


class TagBody(BaseModel):
    name: str
    keywords: List[str]
    color: Optional[str] = "#7c3aed"


class TagUpdateBody(BaseModel):
    name: str
    keywords: List[str]
    color: Optional[str] = "#7c3aed"


# ── Helper: safely extract only JSON-serializable token fields ─

def _safe_token(token) -> dict:
    """
    Authlib tokens can contain non-serializable objects (e.g. userinfo with
    datetime fields). Extract only the fields email_fetcher needs.
    """
    return {
        "access_token":  token.get("access_token"),
        "refresh_token": token.get("refresh_token"),
        "expires_at":    token.get("expires_at"),
        "token_type":    token.get("token_type", "Bearer"),
    }


# ── Routes ────────────────────────────────────────────────────

@app.get("/")
def root():
    return RedirectResponse(url="/app/index.html")


@app.get("/auth/google")
async def google_login(request: Request):
    redirect_uri = "http://127.0.0.1:8080/auth/google/callback"
    return await oauth.google.authorize_redirect(request, redirect_uri)


@app.get("/auth/google/callback")
async def google_callback(request: Request):
    try:
        token = await oauth.google.authorize_access_token(request)
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(status_code=400, detail=f"OAuth failed: {str(e)}")

    try:
        userinfo = token.get('userinfo')
        email    = userinfo['email']
        name     = userinfo.get('name', email)

        user = get_or_create_user_by_email(email, name)

        # ✅ FIX: save only JSON-serializable fields (strips userinfo datetime objects)
        save_user_token(user['id'], _safe_token(token))
        update_user_profile(user['id'], name=name)

        request.session['user_id'] = user['id']

        tags = get_tags(user['id'])
        if len(tags) == 0:
            return RedirectResponse(url="/app/index.html?onboard=1")
        return RedirectResponse(url="/app/index.html")

    except Exception as e:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Login processing failed: {str(e)}")


@app.get("/auth/me")
async def get_me(request: Request):
    user_id = request.session.get('user_id')
    if not user_id:
        raise HTTPException(status_code=401, detail="Not logged in")
    user  = get_user_by_id(user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    tags  = get_tags(user_id)
    token = load_user_token(user_id)
    return {
        "email":           user['email'],
        "name":            user.get('name'),
        "whatsapp":        user.get('whatsapp'),
        "onboarded":       len(tags) > 0,
        "gmail_connected": token is not None,
        "tags":            tags,
    }


@app.get("/auth/logout")
async def logout(request: Request):
    request.session.clear()
    return {"status": "logged out"}


@app.get("/tags")
async def get_user_tags(request: Request):
    user_id = request.session.get('user_id')
    if not user_id:
        raise HTTPException(status_code=401, detail="Not logged in")
    return {"tags": get_tags(user_id)}


@app.post("/tags")
async def create_tag(request: Request, body: TagBody):
    user_id = request.session.get('user_id')
    if not user_id:
        raise HTTPException(status_code=401, detail="Not logged in")
    tag_id = save_tag(user_id, body.name, body.keywords, body.color)
    return {"status": "created", "tag_id": tag_id}


@app.put("/tags/{tag_id}")
async def edit_tag(request: Request, tag_id: int, body: TagUpdateBody):
    user_id = request.session.get('user_id')
    if not user_id:
        raise HTTPException(status_code=401, detail="Not logged in")
    update_tag(tag_id, user_id, body.name, body.keywords, body.color)
    return {"status": "updated"}


@app.delete("/tags/{tag_id}")
async def remove_tag(request: Request, tag_id: int):
    user_id = request.session.get('user_id')
    if not user_id:
        raise HTTPException(status_code=401, detail="Not logged in")
    delete_tag(user_id, tag_id)
    return {"status": "deleted"}


@app.post("/onboard")
async def onboard(request: Request):
    body    = await request.json()
    user_id = request.session.get('user_id')
    if not user_id:
        raise HTTPException(status_code=401, detail="Not logged in")
    whatsapp = body.get('whatsapp', '')
    if whatsapp:
        update_user_profile(user_id, whatsapp=whatsapp)
    for tag in body.get('tags', []):
        save_tag(user_id, tag['name'], tag['keywords'], tag.get('color', '#7c3aed'))
    return {"status": "onboarded"}


@app.get("/messages")
async def get_messages(request: Request, limit: int = 20):
    user_id = request.session.get('user_id')
    if not user_id:
        raise HTTPException(status_code=401, detail="Not logged in")

    token = load_user_token(user_id)
    if not token:
        raise HTTPException(status_code=403, detail="Gmail not connected")

    keywords = get_all_keywords_flat(user_id)
    read_ids = get_read_emails(user_id)

    try:
        emails, updated_token = fetch_emails_for_user(token, max_results=limit)
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Email fetch failed: {str(e)}")

    # Persist refreshed token if the access token was renewed
    if updated_token:
        save_user_token(user_id, _safe_token(updated_token))

    emails = [e for e in emails if e.get('id') not in read_ids]

    try:
        classified = classify_all(emails, keywords=keywords)
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Classification failed: {str(e)}")

    pinned_ids = get_pinned_email_ids(user_id)

    for msg in classified:
        text = f"{msg.get('subject', '')} {msg.get('body', '')}"
        msg['matched_tags'] = get_tags_for_message(user_id, text)

        if msg.get('priority') == 'important' and msg.get('id') not in read_ids:
            pin_important_email(user_id, msg['id'])

    pinned   = [m for m in classified if m['id'] in pinned_ids]
    unpinned = [m for m in classified if m['id'] not in pinned_ids]

    return {"messages": pinned + unpinned}


@app.post("/messages/read")
async def mark_read(request: Request, body: MarkReadBody):
    user_id = request.session.get('user_id')
    if not user_id:
        raise HTTPException(status_code=401, detail="Not logged in")
    mark_email_read(user_id, body.email_id)
    unpin_email(user_id, body.email_id)
    return {"status": "marked read"}


@app.get("/accuracy")
async def get_accuracy(request: Request):
    user_id = request.session.get('user_id')
    if not user_id:
        raise HTTPException(status_code=401, detail="Not logged in")
    try:
        from backend.nlp.accuracy import evaluate
        keywords = get_all_keywords_flat(user_id)
        report   = evaluate(keywords=keywords)
        return report
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))


# ── WhatsApp Demo ─────────────────────────────────────────────

@app.get("/whatsapp/messages")
async def get_whatsapp(request: Request):
    user_id = request.session.get('user_id')
    if not user_id:
        raise HTTPException(status_code=401, detail="Not logged in")
    load_demo_data(user_id)
    messages = get_whatsapp_messages(user_id)
    return {"messages": messages}


@app.post("/whatsapp/read")
async def whatsapp_read(request: Request, body: MarkReadBody):
    user_id = request.session.get('user_id')
    if not user_id:
        raise HTTPException(status_code=401, detail="Not logged in")
    mark_whatsapp_read(user_id, int(body.email_id))
    return {"status": "ok"}


# ── WhatsApp Cloud API Webhook ────────────────────────────────

@app.get("/webhook")
async def whatsapp_verify(
    request: Request,
    hub_mode:         str = Query(None, alias="hub.mode"),
    hub_verify_token: str = Query(None, alias="hub.verify_token"),
    hub_challenge:    str = Query(None, alias="hub.challenge"),
):
    if hub_mode == "subscribe" and hub_verify_token == WA_VERIFY_TOKEN:
        print("[WhatsApp] Webhook verified successfully")
        return PlainTextResponse(hub_challenge)
    raise HTTPException(status_code=403, detail="Verification failed")


@app.post("/webhook")
async def whatsapp_receive(request: Request):
    body_bytes = await request.body()

    if WA_APP_SECRET:
        signature = request.headers.get("X-Hub-Signature-256", "")
        mac      = hmac.new(WA_APP_SECRET.encode("utf-8"), body_bytes, hashlib.sha256)
        expected = "sha256=" + mac.hexdigest()
        if not hmac.compare_digest(signature, expected):
            raise HTTPException(status_code=403, detail="Invalid signature")

    try:
        payload = json.loads(body_bytes)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON body")

    try:
        for entry in payload.get("entry", []):
            for change in entry.get("changes", []):
                value    = change.get("value", {})
                messages = value.get("messages", [])
                contacts = value.get("contacts", [])

                contact_map = {
                    c["wa_id"]: c.get("profile", {}).get("name", c["wa_id"])
                    for c in contacts
                }

                for msg in messages:
                    if msg.get("type") != "text":
                        continue

                    sender_number = msg.get("from", "")
                    sender_name   = contact_map.get(sender_number, sender_number)
                    body_text     = msg.get("text", {}).get("body", "")
                    timestamp     = msg.get("timestamp", "")

                    user = get_user_by_whatsapp(sender_number)
                    if not user:
                        print(f"[WhatsApp] No user found for number {sender_number}")
                        continue

                    user_id  = user["id"]
                    keywords = get_all_keywords_flat(user_id)

                    result     = classify_all(
                        [{"sender": sender_name, "subject": "", "body": body_text, "id": msg.get("id", "")}],
                        keywords=keywords,
                    )
                    classified = result[0] if result else {}

                    save_whatsapp_message(user_id, {
                        "sender":      sender_number,
                        "sender_name": sender_name,
                        "body":        body_text,
                        "timestamp":   timestamp,
                        "priority":    classified.get("priority", "unimportant"),
                        "summary":     classified.get("summary", ""),
                    })

    except Exception as e:
        traceback.print_exc()
        return {"status": "error", "detail": str(e)}

    return {"status": "ok"}


FRONTEND_DIR = os.path.join(os.path.dirname(__file__), '..', 'frontend')
app.mount("/app", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")