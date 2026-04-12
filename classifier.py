import os
from groq import Groq
from dotenv import load_dotenv
from concurrent.futures import ThreadPoolExecutor, as_completed

load_dotenv(dotenv_path=os.path.join(os.path.dirname(__file__), '..', '..', '.env'))

client = Groq(api_key=os.getenv("GROQ_API_KEY"))

SYSTEM_PROMPT = """
You are an advanced NLP email and message classifier and summariser.
You support multilingual content including:
- English
- Telugu (pure or mixed with English, i.e. Tenglish)
- Hindi (pure or mixed with English, i.e. Hinglish)
- Any combination of the above languages in the same message

Given a message, do two things:

1. CLASSIFY into exactly one priority:
   - important       : Urgent, needs action today (deadlines, OTPs, interviews, payments, emergencies)
   - important_later : Has a future deadline (assignments, events, follow-ups, registrations)
   - opportunity     : Career, internship, scholarship, contest, or growth opportunity
   - unimportant     : FYI only, no action needed (newsletters, updates, confirmations)
   - noise           : Spam, promotions, bulk marketing, irrelevant chatter

2. SUMMARISE the message in exactly 5 lines IN ENGLISH regardless of the input language:
   - Line 1: What is this message about? (topic/purpose)
   - Line 2: Who sent it and why?
   - Line 3: Key detail, deadline, or action required
   - Line 4: Any important numbers, links, or names mentioned
   - Line 5: Suggested action for the reader

Important: Always write the summary in English even if the original message is in Telugu or Hindi.
Understand Telugu, Hindi, and mixed-language content fully before classifying.

Respond ONLY in this exact format, nothing else:
priority: <one of: important, important_later, opportunity, unimportant, noise>
summary:
<line 1>
<line 2>
<line 3>
<line 4>
<line 5>
"""

VALID_PRIORITIES = ["important", "important_later", "opportunity", "unimportant", "noise"]


def classify_message(sender: str, subject: str, body: str, keywords: list = None) -> dict:
    """
    Classify a single message.

    Keyword boosting happens ONLY here (not also in classify_all) to avoid
    double-application. The keyword hint injected into the prompt already
    nudges the LLM; the post-hoc boost is a safety net for cases where the
    LLM ignores the hint.
    """
    keyword_hint = ""
    if keywords:
        keyword_hint = (
            f"\nUser priority keywords: {', '.join(keywords)}. "
            "If this message relates to any of these keywords, boost its priority "
            "to at least 'important_later'.\n"
        )

    user_content = f"""
From: {sender}
Subject: {subject}
Body: {body}
{keyword_hint}
"""

    try:
        response = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_content},
            ],
            temperature=0.2,
            max_tokens=300,
        )

        raw = response.choices[0].message.content.strip()
        lines = raw.splitlines()

        priority = "unimportant"
        summary_lines = []
        in_summary = False

        for line in lines:
            if line.startswith("priority:"):
                priority = line.split(":", 1)[1].strip()
            elif line.startswith("summary:"):
                in_summary = True
            elif in_summary and line.strip():
                summary_lines.append(line.strip())

        if priority not in VALID_PRIORITIES:
            priority = "unimportant"

        # Safety-net keyword boost (LLM already received the hint above).
        # Only applied once, here — not repeated in classify_all.
        if keywords and priority in ("unimportant", "noise"):
            text = f"{subject} {body}".lower()
            if any(kw.lower() in text for kw in keywords):
                priority = "important_later"

        summary = "\n".join(summary_lines) if summary_lines else "No summary available."
        return {"priority": priority, "summary": summary}

    except Exception as e:
        print(f"Classifier error: {e}")
        return {"priority": "unimportant", "summary": "Could not classify this message."}


def classify_all(messages: list, keywords: list = None) -> list:
    """
    Classify all messages in parallel (up to 5 concurrent Groq calls)
    and return them sorted by priority.
    """
    if not messages:
        return []

    results = [None] * len(messages)

    with ThreadPoolExecutor(max_workers=5) as executor:
        future_to_index = {
            executor.submit(
                classify_message,
                msg.get("sender", ""),
                msg.get("subject", ""),
                msg.get("body", ""),
                keywords or [],
            ): i
            for i, msg in enumerate(messages)
        }

        for future in as_completed(future_to_index):
            idx = future_to_index[future]
            try:
                classification = future.result()
            except Exception as e:
                print(f"classify_all worker error: {e}")
                classification = {"priority": "unimportant", "summary": "Could not classify this message."}
            results[idx] = {**messages[idx], **classification}

    results.sort(
        key=lambda x: VALID_PRIORITIES.index(x.get("priority", "unimportant"))
        if x.get("priority") in VALID_PRIORITIES else 4
    )

    return results