import sqlite3
import os
import json

DB_PATH = os.path.join(os.path.dirname(__file__), '..', 'quickbrief.db')


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    c = conn.cursor()
    c.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT UNIQUE NOT NULL,
            name TEXT,
            whatsapp TEXT,
            oauth_token TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS tags (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            name TEXT NOT NULL,
            color TEXT DEFAULT '#7c3aed',
            FOREIGN KEY (user_id) REFERENCES users(id)
        );

        CREATE TABLE IF NOT EXISTS tag_keywords (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tag_id INTEGER NOT NULL,
            keyword TEXT NOT NULL,
            FOREIGN KEY (tag_id) REFERENCES tags(id)
        );

        CREATE TABLE IF NOT EXISTS read_emails (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            email_id TEXT NOT NULL,
            UNIQUE(user_id, email_id)
        );

        CREATE TABLE IF NOT EXISTS pinned_emails (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            email_id TEXT NOT NULL,
            UNIQUE(user_id, email_id)
        );
    """)
    conn.commit()
    conn.close()


def get_or_create_user_by_email(email, name=None):
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT * FROM users WHERE email = ?", (email,))
    user = c.fetchone()
    if not user:
        c.execute("INSERT INTO users (email, name) VALUES (?, ?)", (email, name or email))
        conn.commit()
        c.execute("SELECT * FROM users WHERE email = ?", (email,))
        user = c.fetchone()
    conn.close()
    return dict(user)


def get_user_by_id(user_id):
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT * FROM users WHERE id = ?", (user_id,))
    user = c.fetchone()
    conn.close()
    return dict(user) if user else None


def get_all_users():
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT * FROM users")
    users = [dict(u) for u in c.fetchall()]
    conn.close()
    return users


def get_user_by_whatsapp(phone_number: str):
    """
    Direct DB lookup instead of fetching all users and filtering in Python.
    Normalises the number before comparing.
    """
    normalised = phone_number.replace("+", "").replace(" ", "").replace("-", "")
    conn = get_db()
    c = conn.cursor()
    # Try exact match on the stored (possibly normalised) value
    c.execute("SELECT * FROM users WHERE replace(replace(replace(whatsapp,'+',''),' ',''),'-','') = ?",
              (normalised,))
    user = c.fetchone()
    conn.close()
    return dict(user) if user else None


def update_user_profile(user_id, whatsapp=None, name=None):
    conn = get_db()
    c = conn.cursor()
    if whatsapp is not None:
        c.execute("UPDATE users SET whatsapp = ? WHERE id = ?", (whatsapp, user_id))
    if name is not None:
        c.execute("UPDATE users SET name = ? WHERE id = ?", (name, user_id))
    conn.commit()
    conn.close()


# ── OAuth Token Storage (in DB, not flat files) ───────────────

def save_user_token(user_id: int, token: dict):
    conn = get_db()
    c = conn.cursor()
    c.execute("UPDATE users SET oauth_token = ? WHERE id = ?",
              (json.dumps(token), user_id))
    conn.commit()
    conn.close()


def load_user_token(user_id: int) -> dict | None:
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT oauth_token FROM users WHERE id = ?", (user_id,))
    row = c.fetchone()
    conn.close()
    if row and row["oauth_token"]:
        return json.loads(row["oauth_token"])
    return None


# ── Tags ──────────────────────────────────────────────────────

def save_tag(user_id, name, keywords, color="#7c3aed"):
    conn = get_db()
    c = conn.cursor()
    c.execute("INSERT INTO tags (user_id, name, color) VALUES (?, ?, ?)", (user_id, name, color))
    tag_id = c.lastrowid
    for kw in keywords:
        kw = kw.strip().lower()
        if kw:
            c.execute("INSERT INTO tag_keywords (tag_id, keyword) VALUES (?, ?)", (tag_id, kw))
    conn.commit()
    conn.close()
    return tag_id


def get_tags(user_id):
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT * FROM tags WHERE user_id = ?", (user_id,))
    tags = [dict(t) for t in c.fetchall()]
    for tag in tags:
        c.execute("SELECT keyword FROM tag_keywords WHERE tag_id = ?", (tag['id'],))
        tag['keywords'] = [r['keyword'] for r in c.fetchall()]
    conn.close()
    return tags


def delete_tag(user_id, tag_id):
    conn = get_db()
    c = conn.cursor()
    c.execute("DELETE FROM tag_keywords WHERE tag_id = ?", (tag_id,))
    c.execute("DELETE FROM tags WHERE id = ? AND user_id = ?", (tag_id, user_id))
    conn.commit()
    conn.close()


def update_tag(tag_id, user_id, name, keywords, color):
    conn = get_db()
    c = conn.cursor()
    c.execute("UPDATE tags SET name=?, color=? WHERE id=? AND user_id=?", (name, color, tag_id, user_id))
    c.execute("DELETE FROM tag_keywords WHERE tag_id=?", (tag_id,))
    for kw in keywords:
        kw = kw.strip().lower()
        if kw:
            c.execute("INSERT INTO tag_keywords (tag_id, keyword) VALUES (?, ?)", (tag_id, kw))
    conn.commit()
    conn.close()


def get_all_keywords_flat(user_id):
    conn = get_db()
    c = conn.cursor()
    c.execute("""
        SELECT tk.keyword FROM tag_keywords tk
        JOIN tags t ON tk.tag_id = t.id
        WHERE t.user_id = ?
    """, (user_id,))
    rows = c.fetchall()
    conn.close()
    return [r['keyword'] for r in rows]


def get_tags_for_message(user_id, text):
    tags = get_tags(user_id)
    text_lower = text.lower()
    matched = []
    for tag in tags:
        for kw in tag['keywords']:
            if kw in text_lower:
                matched.append(tag['name'])
                break
    return matched


# ── Email persistence ─────────────────────────────────────────

def mark_email_read(user_id, email_id):
    conn = get_db()
    c = conn.cursor()
    c.execute("INSERT OR IGNORE INTO read_emails (user_id, email_id) VALUES (?, ?)", (user_id, email_id))
    conn.commit()
    conn.close()


def get_read_emails(user_id):
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT email_id FROM read_emails WHERE user_id = ?", (user_id,))
    rows = c.fetchall()
    conn.close()
    return {r['email_id'] for r in rows}


def pin_important_email(user_id, email_id):
    """Store only the email_id — data is re-fetched live to avoid stale snapshots."""
    conn = get_db()
    c = conn.cursor()
    c.execute(
        "INSERT OR IGNORE INTO pinned_emails (user_id, email_id) VALUES (?, ?)",
        (user_id, email_id)
    )
    conn.commit()
    conn.close()


def get_pinned_email_ids(user_id) -> set:
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT email_id FROM pinned_emails WHERE user_id = ?", (user_id,))
    rows = c.fetchall()
    conn.close()
    return {r['email_id'] for r in rows}


def unpin_email(user_id, email_id):
    conn = get_db()
    c = conn.cursor()
    c.execute("DELETE FROM pinned_emails WHERE user_id = ? AND email_id = ?", (user_id, email_id))
    conn.commit()
    conn.close()