"""
WhatsApp Cloud API (v19.0) — Nutripolitics interactive chatbot.

How to run and test
-------------------
1. Install: pip install -r requirements.txt
2. Configure .env (WHATSAPP_TOKEN, PHONE_NUMBER_ID, VERIFY_TOKEN, …)
3. Demo text send:  python whatsapp_bot.py
4. Webhook:         python whatsapp_bot.py --webhook
5. Expose with ngrok and point Meta webhook to https://<host>/webhook

Interactive menus (list + reply buttons) work inside the 24-hour customer
care window after the user messages you.
"""

from __future__ import annotations

import argparse
import os
import sys
from typing import Any

import requests
from dotenv import load_dotenv
from flask import Flask, request, jsonify

# Load variables from a local .env file (never commit real secrets).
load_dotenv()

# Secrets / config — loaded only from environment (or local .env via python-dotenv).
# Never hardcode WHATSAPP_TOKEN, VERIFY_TOKEN, or phone IDs in source.
WHATSAPP_TOKEN = os.getenv("WHATSAPP_TOKEN") or os.getenv("ACCESS_TOKEN")
PHONE_NUMBER_ID = os.getenv("PHONE_NUMBER_ID")
RECIPIENT_PHONE = os.getenv("RECIPIENT_PHONE")
VERIFY_TOKEN = os.getenv("VERIFY_TOKEN")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")

API_VERSION = "v19.0"
GRAPH_BASE = f"https://graph.facebook.com/{API_VERSION}"

# ---------------------------------------------------------------------------
# Nutripolitics brand copy
# ---------------------------------------------------------------------------
BRAND_NAME = "Nutripolitics"
BRAND_TAGLINE = "Your transformation journey truly matters"

CTA_LINE = (
    "👉 If interested reply *interested* — if not reply *not interested*.\n"
    "Or just tap a quick-reply button below."
)

PROGRAM_DETAILS_TEXT = (
    f"🌿 *Welcome to {BRAND_NAME}!*\n"
    f"_{BRAND_TAGLINE}_\n\n"
    "✨ *What's Included*\n"
    "• Fully customized diet plans\n"
    "• *90-days transformation program*\n"
    "• Daily follow-ups (*11 AM to 8 PM IST*, Mon–Sat)\n"
    "• New diet chart every 30 days (*4 total custom charts*)\n"
    "• Workout videos provided together\n\n"
    f"{CTA_LINE}"
)

PRICING_TEXT = (
    f"💰 *{BRAND_NAME} — Pricing & Fee*\n\n"
    "📦 *90-Days Transformation Program*\n"
    "• Program fee: *₹10,500*\n"
    "• GST (*18%*): *₹1,890*\n"
    "• *Total: ₹12,390* for the entire 90 days\n\n"
    "✅ Single payment\n"
    "✅ No discount / no hidden fees\n\n"
    f"{CTA_LINE}"
)

INTERESTED_TEXT = (
    f"🤝 *Awesome — you're in with {BRAND_NAME}!*\n\n"
    f"_{BRAND_TAGLINE}_\n\n"
    "You're one step away from starting your transformation.\n\n"
    "*Next steps (onboarding):*\n"
    "1️⃣ Share your *full name*\n"
    "2️⃣ Share your *city* & preferred start date\n"
    "3️⃣ We'll send the *payment link* for *₹12,390* "
    "(*₹10,500* + GST *18%*)\n"
    "4️⃣ After payment, your coach kicks off your custom plan\n\n"
    "Reply with your *name* to begin 💚"
)

NOT_INTERESTED_TEXT = (
    f"No worries at all 🌿\n\n"
    f"*{BRAND_NAME}* is here whenever you're ready.\n"
    f"_{BRAND_TAGLINE}_\n\n"
    "Tap *Main Menu* anytime if you'd like to explore again."
)

WELCOME_BODY = (
    f"🌿 *Welcome to {BRAND_NAME}!*\n"
    f"_{BRAND_TAGLINE}_\n\n"
    "✨ Fully customized diet plans\n"
    "✨ 90-days transformation program\n"
    "✨ Daily follow-ups (11 AM–8 PM IST, Mon–Sat)\n"
    "✨ New diet chart every 30 days (4 charts)\n"
    "✨ Workout videos included\n\n"
    "💰 Fee: *₹10,500 + GST 18% = ₹12,390* (single payment)\n\n"
    "Tap a button below to continue 👇"
)

# Stable interactive IDs (returned by Meta when the user taps).
ID_PROGRAM = "program_details"
ID_PRICING = "pricing"
ID_INTERESTED = "interested"
ID_NOT_INTERESTED = "not_interested"
ID_MENU = "main_menu"

# Avoid double-replies when Meta retries the same webhook delivery.
_PROCESSED_MESSAGE_IDS: set[str] = set()
_PROCESSED_MESSAGE_IDS_MAX = 500


def _require_env(*names: str) -> None:
    """Exit early if required environment variables are missing."""
    missing = []
    for name in names:
        if name == "WHATSAPP_TOKEN":
            if not (os.getenv("WHATSAPP_TOKEN") or os.getenv("ACCESS_TOKEN")):
                missing.append("WHATSAPP_TOKEN")
        elif not os.getenv(name):
            missing.append(name)
    if missing:
        print(
            "Missing required environment variable(s): "
            + ", ".join(missing)
            + "\nCopy .env.example to .env and fill in your credentials.",
            file=sys.stderr,
        )
        sys.exit(1)


def _normalize_wa_phone(phone: str) -> str:
    """Normalize to digits-only E.164 (no '+', spaces, or dashes)."""
    return (
        str(phone)
        .strip()
        .replace("+", "")
        .replace(" ", "")
        .replace("-", "")
        .replace("(", "")
        .replace(")", "")
    )


def _post_whatsapp_message(
    payload: dict[str, Any],
    *,
    phone_number_id: str | None = None,
    access_token: str | None = None,
) -> dict[str, Any]:
    """
    POST any WhatsApp Cloud API message payload and log the full response.
    """
    token = access_token or WHATSAPP_TOKEN
    phone_id = phone_number_id or PHONE_NUMBER_ID
    if not token or not phone_id:
        raise ValueError("WHATSAPP_TOKEN and PHONE_NUMBER_ID are required.")

    url = f"{GRAPH_BASE}/{phone_id}/messages"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }

    print("[graph] POST", url)
    print("[graph] Request payload:", payload)

    response = requests.post(url, headers=headers, json=payload, timeout=30)

    print(f"[graph] Response status: {response.status_code}")
    try:
        response_data: dict[str, Any] | list[Any] | str = response.json()
    except ValueError:
        response_data = response.text
    print(f"[graph] Response body: {response_data}")

    if not response.ok:
        print(
            f"[graph] ERROR HTTP {response.status_code} -> {response_data}",
            file=sys.stderr,
        )
        response.raise_for_status()

    if isinstance(response_data, dict):
        return response_data
    return {"raw": response_data}


def send_text_message(
    to: str,
    body: str,
    *,
    access_token: str | None = None,
    phone_number_id: str | None = None,
) -> dict[str, Any]:
    """Send a plain-text WhatsApp message."""
    recipient = _normalize_wa_phone(to)
    if not recipient.isdigit():
        raise ValueError(f"Invalid WhatsApp recipient phone: {to!r}")

    payload = {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": recipient,
        "type": "text",
        "text": {"body": body},
    }
    return _post_whatsapp_message(
        payload,
        phone_number_id=phone_number_id,
        access_token=access_token,
    )


def send_interactive_buttons(
    to: str,
    body_text: str,
    buttons: list[dict[str, str]],
    *,
    header_text: str | None = None,
    footer_text: str | None = None,
    phone_number_id: str | None = None,
) -> dict[str, Any]:
    """
    Send interactive reply buttons (Meta max: 3 buttons, title ≤ 20 chars).

    buttons: list of {"id": "...", "title": "..."} (1–3 items).
    """
    recipient = _normalize_wa_phone(to)
    if not recipient.isdigit():
        raise ValueError(f"Invalid WhatsApp recipient phone: {to!r}")
    if not 1 <= len(buttons) <= 3:
        raise ValueError("WhatsApp reply buttons require 1–3 options.")

    action_buttons = []
    for btn in buttons:
        title = btn["title"][:20]
        action_buttons.append(
            {
                "type": "reply",
                "reply": {"id": btn["id"], "title": title},
            }
        )

    interactive: dict[str, Any] = {
        "type": "button",
        "body": {"text": body_text},
        "action": {"buttons": action_buttons},
    }
    if header_text:
        interactive["header"] = {"type": "text", "text": header_text[:60]}
    if footer_text:
        interactive["footer"] = {"text": footer_text[:60]}

    payload = {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": recipient,
        "type": "interactive",
        "interactive": interactive,
    }
    return _post_whatsapp_message(payload, phone_number_id=phone_number_id)


def send_interactive_list(
    to: str,
    body_text: str,
    button_label: str,
    rows: list[dict[str, str]],
    *,
    header_text: str | None = None,
    footer_text: str | None = None,
    section_title: str = "Menu",
    phone_number_id: str | None = None,
) -> dict[str, Any]:
    """
    Send an interactive list menu (ideal for 4+ options).

    rows: list of {"id", "title", optional "description"}.
    """
    recipient = _normalize_wa_phone(to)
    if not recipient.isdigit():
        raise ValueError(f"Invalid WhatsApp recipient phone: {to!r}")
    if not rows:
        raise ValueError("List message requires at least one row.")

    formatted_rows = []
    for row in rows[:10]:
        item: dict[str, str] = {
            "id": row["id"][:200],
            "title": row["title"][:24],
        }
        if row.get("description"):
            item["description"] = row["description"][:72]
        formatted_rows.append(item)

    interactive: dict[str, Any] = {
        "type": "list",
        "body": {"text": body_text},
        "action": {
            "button": button_label[:20],
            "sections": [
                {
                    "title": section_title[:24],
                    "rows": formatted_rows,
                }
            ],
        },
    }
    if header_text:
        interactive["header"] = {"type": "text", "text": header_text[:60]}
    if footer_text:
        interactive["footer"] = {"text": footer_text[:60]}

    payload = {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": recipient,
        "type": "interactive",
        "interactive": interactive,
    }
    return _post_whatsapp_message(payload, phone_number_id=phone_number_id)


def send_main_menu(to: str, *, phone_number_id: str | None = None) -> dict[str, Any]:
    """
    Welcome message with 3 Meta reply buttons (max allowed by WhatsApp).

    Button titles stay ≤ 20 chars (Meta limit); emojis live in the body text.
    """
    return send_interactive_buttons(
        to,
        body_text=WELCOME_BODY,
        header_text=f"🌿 {BRAND_NAME}",
        footer_text=BRAND_TAGLINE,
        buttons=[
            {"id": ID_PROGRAM, "title": "Program Details"},
            {"id": ID_PRICING, "title": "Pricing & Fee"},
            {"id": ID_INTERESTED, "title": "I'm Interested!"},
        ],
        phone_number_id=phone_number_id,
    )


def send_next_step_buttons(
    to: str,
    body_text: str,
    *,
    phone_number_id: str | None = None,
) -> dict[str, Any]:
    """Follow-up CTA buttons after program/pricing content (max 3)."""
    return send_interactive_buttons(
        to,
        body_text=body_text,
        header_text=f"🌿 {BRAND_NAME}",
        footer_text=BRAND_TAGLINE,
        buttons=[
            {"id": ID_INTERESTED, "title": "I'm Interested!"},
            {"id": ID_NOT_INTERESTED, "title": "Not Interested"},
            {"id": ID_MENU, "title": "Main Menu"},
        ],
        phone_number_id=phone_number_id,
    )


def extract_incoming_messages(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """
    Normalize inbound WhatsApp messages (text + interactive taps).

    Interactive taps expose: interactive_id, interactive_title.
    """
    messages: list[dict[str, Any]] = []
    for entry in payload.get("entry", []) or []:
        if not isinstance(entry, dict):
            continue
        for change in entry.get("changes", []) or []:
            if not isinstance(change, dict):
                continue
            value = change.get("value") or {}
            if not isinstance(value, dict):
                continue

            wa_id_by_from: dict[str, str] = {}
            for contact in value.get("contacts") or []:
                if isinstance(contact, dict) and contact.get("wa_id"):
                    wa_id = str(contact["wa_id"])
                    wa_id_by_from[wa_id] = wa_id

            metadata_phone_id = (value.get("metadata") or {}).get("phone_number_id")

            for msg in value.get("messages") or []:
                if not isinstance(msg, dict):
                    continue

                sender = msg.get("from")
                reply_to = wa_id_by_from.get(str(sender), sender) if sender else None
                msg_type = msg.get("type")
                text_body = None
                interactive_id = None
                interactive_title = None

                if msg_type == "text":
                    text_obj = msg.get("text") or {}
                    if isinstance(text_obj, dict):
                        text_body = text_obj.get("body")
                elif msg_type == "interactive":
                    interactive = msg.get("interactive") or {}
                    itype = interactive.get("type")
                    if itype == "button_reply":
                        br = interactive.get("button_reply") or {}
                        interactive_id = br.get("id")
                        interactive_title = br.get("title")
                        text_body = interactive_title
                    elif itype == "list_reply":
                        lr = interactive.get("list_reply") or {}
                        interactive_id = lr.get("id")
                        interactive_title = lr.get("title")
                        text_body = interactive_title

                messages.append(
                    {
                        "from_": reply_to,
                        "message_id": msg.get("id"),
                        "type": msg_type,
                        "text": text_body,
                        "interactive_id": interactive_id,
                        "interactive_title": interactive_title,
                        "timestamp": msg.get("timestamp"),
                        "phone_number_id": metadata_phone_id,
                    }
                )
    return messages


def extract_status_updates(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Extract delivery/read/failed status updates."""
    statuses: list[dict[str, Any]] = []
    for entry in payload.get("entry", []) or []:
        if not isinstance(entry, dict):
            continue
        for change in entry.get("changes", []) or []:
            if not isinstance(change, dict):
                continue
            value = change.get("value") or {}
            if not isinstance(value, dict):
                continue
            for status in value.get("statuses") or []:
                if not isinstance(status, dict):
                    continue
                statuses.append(
                    {
                        "id": status.get("id"),
                        "status": status.get("status"),
                        "recipient_id": status.get("recipient_id"),
                        "timestamp": status.get("timestamp"),
                        "errors": status.get("errors") or [],
                    }
                )
    return statuses


def _contains_any(text: str, keywords: tuple[str, ...]) -> bool:
    return any(keyword in text for keyword in keywords)


def resolve_intent(
    *,
    interactive_id: str | None,
    text: str | None,
) -> str:
    """
    Map a button/list tap or free-typed text to a stable intent key.

    Button taps arrive as interactive -> button_reply -> id.
    """
    if interactive_id in {
        ID_PROGRAM,
        ID_PRICING,
        ID_INTERESTED,
        ID_NOT_INTERESTED,
        ID_MENU,
    }:
        return interactive_id

    lowered = (text or "").strip().lower()
    if not lowered:
        return "fallback"

    if lowered in {"hi", "hello", "hey", "hola", "namaste", "yo", "hii", "hiii"} or _contains_any(
        lowered, ("good morning", "good afternoon", "good evening", "start", "menu", "help")
    ):
        return ID_MENU

    # Check "not interested" before "interested" so the longer phrase wins.
    if _contains_any(lowered, ("not interested", "no thanks", "no thank", "not now")):
        return ID_NOT_INTERESTED

    if _contains_any(
        lowered,
        (
            "program",
            "details",
            "what's included",
            "whats included",
            "diet",
            "transformation",
            "workout",
            "90",
        ),
    ):
        return ID_PROGRAM

    if _contains_any(lowered, ("price", "pricing", "fee", "cost", "gst", "12390", "10500", "₹")):
        return ID_PRICING

    if lowered == "interested" or _contains_any(
        lowered,
        ("i'm interested", "im interested", "enroll", "join", "sign up", "signup", "buy", "payment", "pay"),
    ):
        return ID_INTERESTED

    if _contains_any(lowered, ("thank", "thanks", "thx")):
        return "thanks"

    if _contains_any(lowered, ("bye", "goodbye", "see you")):
        return "bye"

    return "fallback"


def handle_intent(
    intent: str,
    to: str,
    *,
    phone_number_id: str | None = None,
    user_text: str | None = None,
) -> None:
    """Send the right Nutripolitics interactive / text response for an intent."""
    kwargs: dict[str, Any] = {"phone_number_id": phone_number_id}

    if intent == ID_MENU:
        print("[chatbot] Sending interactive welcome reply buttons")
        send_main_menu(to, **kwargs)
        return

    if intent == ID_PROGRAM:
        print("[chatbot] Sending Program Details + CTA buttons")
        send_next_step_buttons(to, PROGRAM_DETAILS_TEXT, **kwargs)
        return

    if intent == ID_PRICING:
        print("[chatbot] Sending Pricing & Fee + CTA buttons")
        send_next_step_buttons(to, PRICING_TEXT, **kwargs)
        return

    if intent == ID_INTERESTED:
        print("[chatbot] Sending onboarding / payment next steps")
        send_interactive_buttons(
            to,
            body_text=INTERESTED_TEXT,
            header_text=f"🌿 {BRAND_NAME}",
            footer_text="Single payment · ₹12,390",
            buttons=[
                {"id": ID_PRICING, "title": "Pricing & Fee"},
                {"id": ID_PROGRAM, "title": "Program Details"},
                {"id": ID_MENU, "title": "Main Menu"},
            ],
            **kwargs,
        )
        return

    if intent == ID_NOT_INTERESTED:
        print("[chatbot] User not interested — soft close + menu")
        send_interactive_buttons(
            to,
            body_text=NOT_INTERESTED_TEXT,
            header_text=f"🌿 {BRAND_NAME}",
            footer_text=BRAND_TAGLINE,
            buttons=[
                {"id": ID_MENU, "title": "Main Menu"},
                {"id": ID_PROGRAM, "title": "Program Details"},
                {"id": ID_PRICING, "title": "Pricing & Fee"},
            ],
            **kwargs,
        )
        return

    if intent == "thanks":
        send_next_step_buttons(
            to,
            f"You're so welcome! 💚\n\n*{BRAND_NAME}* is here whenever you're ready.\n"
            f"_{BRAND_TAGLINE}_",
            **kwargs,
        )
        return

    if intent == "bye":
        send_text_message(
            to,
            f"Goodbye for now! 👋\n\n*{BRAND_NAME}* — {BRAND_TAGLINE}\n"
            "Message us anytime to restart your journey.",
            **kwargs,
        )
        return

    # Fallback: acknowledge + show the same 3 reply buttons
    preview = (user_text or "").strip()
    if len(preview) > 160:
        preview = preview[:157] + "..."
    note = f'I heard: "{preview}"\n\n' if preview else ""
    send_interactive_buttons(
        to,
        body_text=(
            f"{note}🌿 *Welcome to {BRAND_NAME}!*\n"
            f"_{BRAND_TAGLINE}_\n\n"
            "Tap a button for program details, pricing, or to get started."
        ),
        header_text=f"🌿 {BRAND_NAME}",
        footer_text=BRAND_TAGLINE,
        buttons=[
            {"id": ID_PROGRAM, "title": "Program Details"},
            {"id": ID_PRICING, "title": "Pricing & Fee"},
            {"id": ID_INTERESTED, "title": "I'm Interested!"},
        ],
        **kwargs,
    )


def _remember_message_id(message_id: str | None) -> bool:
    if not message_id:
        return True
    if message_id in _PROCESSED_MESSAGE_IDS:
        return False
    _PROCESSED_MESSAGE_IDS.add(message_id)
    if len(_PROCESSED_MESSAGE_IDS) > _PROCESSED_MESSAGE_IDS_MAX:
        for old_id in list(_PROCESSED_MESSAGE_IDS)[: _PROCESSED_MESSAGE_IDS_MAX // 2]:
            _PROCESSED_MESSAGE_IDS.discard(old_id)
    return True


def handle_incoming_message(data: dict[str, Any]) -> None:
    """
    Chatbot entrypoint: parse text/button tap → intent → interactive reply.
    """
    from_phone = data.get("from_") or data.get("from")
    message_text = data.get("text")
    message_type = data.get("type")
    message_id = data.get("message_id")
    interactive_id = data.get("interactive_id")
    inbound_phone_number_id = data.get("phone_number_id") or PHONE_NUMBER_ID

    print(
        f"[inbound] from={from_phone!r} type={message_type!r} "
        f"id={message_id!r} text={message_text!r} "
        f"interactive_id={interactive_id!r}"
    )

    if not from_phone:
        print("[inbound] Skipping: missing sender phone number.")
        return

    if not _remember_message_id(message_id):
        print(f"[inbound] Skipping duplicate message_id={message_id!r}")
        return

    # Unsupported media → nudge toward the tap menu.
    if message_type not in {None, "text", "interactive"}:
        send_main_menu(str(from_phone), phone_number_id=str(inbound_phone_number_id))
        return

    intent = resolve_intent(interactive_id=interactive_id, text=message_text)
    print(f"[chatbot] Resolved intent={intent!r} for {from_phone}")

    handle_intent(
        intent,
        str(from_phone),
        phone_number_id=str(inbound_phone_number_id) if inbound_phone_number_id else None,
        user_text=message_text,
    )


# ---------------------------------------------------------------------------
# Flask webhook
# ---------------------------------------------------------------------------
app = Flask(__name__)


@app.get("/webhook")
def verify_webhook():
    """Meta webhook verification (hub.challenge handshake)."""
    mode = request.args.get("hub.mode")
    token = request.args.get("hub.verify_token")
    challenge = request.args.get("hub.challenge")

    if not VERIFY_TOKEN:
        print("[webhook] VERIFY_TOKEN is not set in the environment.", file=sys.stderr)
        return "Server misconfigured", 500

    if mode == "subscribe" and token == VERIFY_TOKEN:
        print("[webhook] Verification succeeded.")
        return challenge or "", 200

    print("[webhook] Verification failed (token mismatch or bad mode).")
    return "Forbidden", 403


@app.post("/webhook")
def receive_webhook():
    """Receive inbound WhatsApp events; always ACK with 200."""
    try:
        payload = request.get_json(silent=True) or {}
        if not isinstance(payload, dict):
            print("[webhook] Ignoring non-object JSON payload.")
            return jsonify({"status": "ignored"}), 200

        print("[webhook] Received event object=", payload.get("object"))

        statuses = extract_status_updates(payload)
        for status in statuses:
            print(
                f"[status] id={status.get('id')} status={status.get('status')} "
                f"to={status.get('recipient_id')} errors={status.get('errors')}"
            )
            if status.get("status") == "failed" or status.get("errors"):
                print(
                    "[status] DELIVERY PROBLEM — check error code/title above.",
                    file=sys.stderr,
                )

        messages = extract_incoming_messages(payload)
        if not messages and not statuses:
            print("[webhook] No messages or statuses in payload (ok).")

        for message in messages:
            try:
                handle_incoming_message(message)
            except Exception as exc:  # noqa: BLE001 — keep webhook alive
                print(f"[webhook] Error handling message: {exc}", file=sys.stderr)

        return jsonify({"status": "ok"}), 200
    except Exception as exc:  # noqa: BLE001 — never 5xx on Meta callbacks
        print(f"[webhook] Unexpected error: {exc}", file=sys.stderr)
        return jsonify({"status": "error_logged"}), 200


@app.get("/")
def health():
    return jsonify(
        {
            "service": "nutripolitics-whatsapp-bot",
            "brand": BRAND_NAME,
            "api_version": API_VERSION,
        }
    ), 200


def run_send_demo() -> None:
    """Send the interactive main menu to RECIPIENT_PHONE (smoke test)."""
    _require_env("WHATSAPP_TOKEN", "PHONE_NUMBER_ID", "RECIPIENT_PHONE")
    assert RECIPIENT_PHONE is not None

    print(f"Sending Nutripolitics main menu to {RECIPIENT_PHONE}...")
    result = send_main_menu(RECIPIENT_PHONE)
    print("API response:", result)


def _flask_debug_enabled() -> bool:
    """Debug only when explicitly enabled via FLASK_ENV / FLASK_DEBUG."""
    flask_env = (os.environ.get("FLASK_ENV") or os.environ.get("ENV") or "").lower()
    flask_debug = (os.environ.get("FLASK_DEBUG") or "").lower()
    return flask_env == "development" or flask_debug in {"1", "true", "yes"}


# ---------------------------------------------------------------------------
# Entrypoint
# - Render/production: Gunicorn loads `app` via Procfile — this block is skipped.
# - Local webhook:     python whatsapp_bot.py --webhook
# - Local demo send:   python whatsapp_bot.py
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Nutripolitics WhatsApp Cloud API v19.0 chatbot."
    )
    parser.add_argument(
        "--webhook",
        action="store_true",
        help="Start the Flask webhook server instead of sending a demo menu.",
    )
    args = parser.parse_args()

    if args.webhook:
        _require_env("WHATSAPP_TOKEN", "PHONE_NUMBER_ID", "VERIFY_TOKEN")
        port = int(os.environ.get("PORT", 5000))
        debug = _flask_debug_enabled()  # off unless FLASK_ENV=development
        print(f"Starting Flask on 0.0.0.0:{port} (debug={debug})")
        app.run(host="0.0.0.0", port=port, debug=debug, use_reloader=False)
    else:
        run_send_demo()
