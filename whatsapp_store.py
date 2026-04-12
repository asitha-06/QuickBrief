"""
whatsapp_store.py

Handles in-memory WhatsApp message storage.

Demo mode: load_demo_data() seeds fake messages for UI testing.
Real mode: save_whatsapp_message() is called by the /webhook POST endpoint
           when actual messages arrive from Meta WhatsApp Cloud API.

To switch from demo to real:
1. Comment out `load_demo_data(user_id)` in main.py → get_whatsapp()
2. Set up your Meta webhook (see WhatsApp launch guide below)
3. Messages will arrive via POST /webhook and be stored via save_whatsapp_message()
"""

from backend.nlp.classifier import classify_message

# In-memory store: { user_id: [message_dict, ...] }
_store: dict = {}
_id_counter: dict = {}


def _next_id(user_id: int) -> int:
    _id_counter[user_id] = _id_counter.get(user_id, 0) + 1
    return _id_counter[user_id]


def save_whatsapp_message(user_id: int, msg: dict):
    """
    Save a real WhatsApp message for a user.
    msg should have: sender, sender_name, body, timestamp, priority, summary

    Called by main.py /webhook POST when a real message arrives.
    """
    if user_id not in _store:
        _store[user_id] = []

    message = {
        "id": _next_id(user_id),
        "sender": msg.get("sender", ""),
        "sender_name": msg.get("sender_name", msg.get("sender", "")),
        "body": msg.get("body", ""),
        "timestamp": msg.get("timestamp", ""),
        "priority": msg.get("priority", "unimportant"),
        "summary": msg.get("summary", ""),
        "read": False,
        "source": "whatsapp_real",
    }
    _store[user_id].insert(0, message)  # newest first


def load_demo_data(user_id: int):
    """
    Seeds demo WhatsApp messages for a user if they have none yet.
    Remove the call to this function in main.py once real WhatsApp is connected.
    """
    if user_id in _store and _store[user_id]:
        return  # already loaded

    if user_id not in _store:
        _store[user_id] = []

    demo_messages = [
        {
            "sender": "+91 98765 43210",
            "sender_name": "Ravi Kumar",
            "body": "Bro, tomorrow internship drive unnadhi CS department lo. 9 AM ki register cheyyi. Don't miss it!",
            "timestamp": "2026-04-06 08:30",
        },
        {
            "sender": "+91 87654 32109",
            "sender_name": "Priya",
            "body": "Hey, machine learning assignment submit chesava? Tomorrow last date hai. Professor strict hai.",
            "timestamp": "2026-04-05 22:15",
        },
        {
            "sender": "+91 76543 21098",
            "sender_name": "Amit",
            "body": "Netflix ka new season aa gaya! Aaj raat dekh rahe ho? Party mein sab aa rahe hain.",
            "timestamp": "2026-04-05 18:00",
        },
        {
            "sender": "+91 65432 10987",
            "sender_name": "College Group",
            "body": "Special discount on pizza — order before midnight and get 40% off! Use code PIZZA40.",
            "timestamp": "2026-04-05 14:30",
        },
        {
            "sender": "+91 54321 09876",
            "sender_name": "Dr. Suresh (HOD)",
            "body": "All students: Seminar on AI and Robotics tomorrow 2 PM, Seminar Hall B. Attendance mandatory.",
            "timestamp": "2026-04-05 11:00",
        },
        {
            "sender": "+91 43210 98765",
            "sender_name": "Anjali",
            "body": "Hackathon registration closes tonight 11:59 PM. Prize pool Rs.50,000. Team lo join avutava?",
            "timestamp": "2026-04-04 20:00",
        },
    ]

    for raw in demo_messages:
        # Classify each demo message through the same NLP pipeline
        result = classify_message(
            sender=raw["sender_name"],
            subject="",
            body=raw["body"],
            keywords=[]
        )
        save_whatsapp_message(user_id, {
            **raw,
            "priority": result.get("priority", "unimportant"),
            "summary": result.get("summary", ""),
        })


def get_whatsapp_messages(user_id: int) -> list:
    """Return all unread WhatsApp messages for a user, newest first."""
    messages = _store.get(user_id, [])
    return [m for m in messages if not m.get("read", False)]


def mark_whatsapp_read(user_id: int, msg_id: int):
    """Mark a WhatsApp message as read by its ID."""
    for msg in _store.get(user_id, []):
        if msg["id"] == msg_id:
            msg["read"] = True
            break