import os
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
import base64

SCOPES = ['https://www.googleapis.com/auth/gmail.readonly']


def get_gmail_service_from_token(token: dict):
    creds = Credentials(
        token=token.get('access_token'),
        refresh_token=token.get('refresh_token'),
        token_uri='https://oauth2.googleapis.com/token',
        client_id=os.getenv("GOOGLE_CLIENT_ID"),
        client_secret=os.getenv("GOOGLE_CLIENT_SECRET"),
        scopes=SCOPES
    )

    refreshed = False
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
        refreshed = True

    # Return the service AND a flag + updated token dict so the caller
    # can persist the refreshed credentials back to the DB.
    updated_token = None
    if refreshed:
        updated_token = {
            **token,
            "access_token": creds.token,
            "expires_at": creds.expiry.timestamp() if creds.expiry else None,
        }

    service = build('gmail', 'v1', credentials=creds)
    return service, updated_token


def get_body(payload):
    body = ""
    if 'parts' in payload:
        for part in payload['parts']:
            if part['mimeType'] == 'text/plain':
                data = part['body'].get('data', '')
                if data:
                    body = base64.urlsafe_b64decode(data).decode('utf-8', errors='ignore')
                    break
        if not body:
            for part in payload['parts']:
                if part['mimeType'] == 'text/html':
                    data = part['body'].get('data', '')
                    if data:
                        body = base64.urlsafe_b64decode(data).decode('utf-8', errors='ignore')
                        break
    else:
        data = payload['body'].get('data', '')
        if data:
            body = base64.urlsafe_b64decode(data).decode('utf-8', errors='ignore')
    return body.strip()


def fetch_emails_for_user(token: dict, max_results: int = 20):
    """
    Returns (emails, updated_token).
    updated_token is None if no refresh happened; otherwise the caller must
    persist it so the next request does not need to refresh again.
    """
    service, updated_token = get_gmail_service_from_token(token)

    results = service.users().messages().list(
        userId='me', labelIds=['INBOX'], maxResults=max_results
    ).execute()
    messages = results.get('messages', [])

    emails = []
    for msg in messages:
        msg_data = service.users().messages().get(
            userId='me', id=msg['id'], format='full'
        ).execute()
        headers = msg_data['payload']['headers']
        subject   = next((h['value'] for h in headers if h['name'] == 'Subject'), '(no subject)')
        sender    = next((h['value'] for h in headers if h['name'] == 'From'), '(unknown)')
        date      = next((h['value'] for h in headers if h['name'] == 'Date'), '')
        body      = get_body(msg_data['payload'])
        thread_id = msg_data.get('threadId', msg['id'])
        gmail_url = f"https://mail.google.com/mail/u/0/#inbox/{thread_id}"

        emails.append({
            "id": msg['id'],
            "thread_id": thread_id,
            "gmail_url": gmail_url,
            "sender": sender,
            "subject": subject,
            # Single truncation point — 800 chars here, classifier receives it as-is
            "body": body[:800],
            "date": date,
            "source": "gmail"
        })

    return emails, updated_token