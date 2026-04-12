"""
backend/nlp/accuracy.py

Evaluates classifier accuracy against a small set of labelled test messages.
The /accuracy endpoint in main.py calls evaluate(keywords=...) and returns
the report as JSON.
"""

from backend.nlp.classifier import classify_message, VALID_PRIORITIES

# ── Labelled test dataset ─────────────────────────────────────
# Each entry has a known correct priority so we can measure accuracy.
TEST_MESSAGES = [
    {
        "sender": "hr@company.com",
        "subject": "Interview scheduled for tomorrow 10 AM",
        "body": "Please join the Zoom interview link tomorrow at 10 AM sharp. Bring your resume.",
        "expected": "important",
    },
    {
        "sender": "bank@alerts.com",
        "subject": "Your OTP is 482910",
        "body": "Use OTP 482910 to complete your transaction. Valid for 5 minutes.",
        "expected": "important",
    },
    {
        "sender": "university@edu.in",
        "subject": "Assignment submission deadline: 15th Jan",
        "body": "Submit your project report by 15th January 11:59 PM on the portal.",
        "expected": "important_later",
    },
    {
        "sender": "events@college.com",
        "subject": "Hackathon registration open till Friday",
        "body": "Register for the annual hackathon before Friday. Cash prizes worth 50,000.",
        "expected": "opportunity",
    },
    {
        "sender": "noreply@linkedin.com",
        "subject": "internship opportunity at Google",
        "body": "A new internship at Google matches your profile. Apply before the deadline.",
        "expected": "opportunity",
    },
    {
        "sender": "newsletter@medium.com",
        "subject": "Top 10 Python tips this week",
        "body": "Here are the top 10 Python tips curated for you this week. Happy reading!",
        "expected": "unimportant",
    },
    {
        "sender": "offers@flipkart.com",
        "subject": "SALE! 80% off today only",
        "body": "Mega sale live now. Shop electronics, fashion and more at 80% discount.",
        "expected": "noise",
    },
    {
        "sender": "promo@spam.com",
        "subject": "You won a free iPhone! Click here",
        "body": "Congratulations! You have been selected to receive a free iPhone. Claim now.",
        "expected": "noise",
    },
    {
        "sender": "professor@university.edu",
        "subject": "Class rescheduled to next Monday",
        "body": "Dear students, tomorrow's class is rescheduled to next Monday at the same time.",
        "expected": "important_later",
    },
    {
        "sender": "admin@hostel.in",
        "subject": "Fee payment reminder",
        "body": "Your hostel fee of Rs. 25,000 is due by 31st of this month. Pay via portal.",
        "expected": "important",
    },
]


def evaluate(keywords: list = None) -> dict:
    """
    Run the classifier on TEST_MESSAGES and return an accuracy report.

    Returns:
        {
            "total": int,
            "correct": int,
            "accuracy_percent": float,
            "results": [ { sender, subject, expected, predicted, correct }, ... ]
        }
    """
    total   = len(TEST_MESSAGES)
    correct = 0
    results = []

    for msg in TEST_MESSAGES:
        classification = classify_message(
            sender=msg["sender"],
            subject=msg["subject"],
            body=msg["body"],
            keywords=keywords or [],
        )
        predicted  = classification.get("priority", "unimportant")
        is_correct = predicted == msg["expected"]
        if is_correct:
            correct += 1

        results.append({
            "sender":    msg["sender"],
            "subject":   msg["subject"],
            "expected":  msg["expected"],
            "predicted": predicted,
            "correct":   is_correct,
        })

    accuracy = round((correct / total) * 100, 1) if total > 0 else 0.0

    return {
        "total":            total,
        "correct":          correct,
        "accuracy_percent": accuracy,
        "results":          results,
    }