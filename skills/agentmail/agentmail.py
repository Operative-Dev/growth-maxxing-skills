#!/usr/bin/env python3
"""
AgentMail CLI Helper

Simple Python script for common AgentMail operations.
Reads API key from AGENTMAIL.md or environment variable.
"""

import os
import sys
import json
import argparse
import base64
from pathlib import Path

try:
    import requests
except ImportError:
    print("Error: requests library not installed. Run: pip install requests")
    sys.exit(1)

# Configuration
BASE_URL = "https://api.agentmail.to/v0"
WORKSPACE_ROOT = Path("/root/.openclaw/workspace")
AGENTMAIL_MD = WORKSPACE_ROOT / "AGENTMAIL.md"


def get_api_key():
    """Get API key from environment or AGENTMAIL.md"""
    # Try environment first
    api_key = os.environ.get("AGENTMAIL_API_KEY")
    if api_key:
        return api_key
    
    # Try AGENTMAIL.md
    if AGENTMAIL_MD.exists():
        content = AGENTMAIL_MD.read_text()
        for line in content.split("\n"):
            if "**API Key:**" in line:
                return line.split("**API Key:**")[1].strip()
    
    print("Error: No API key found. Set AGENTMAIL_API_KEY env var or update AGENTMAIL.md")
    sys.exit(1)


def make_request(method, endpoint, **kwargs):
    """Make authenticated request to AgentMail API"""
    api_key = get_api_key()
    url = f"{BASE_URL}{endpoint}"
    
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json"
    }
    
    response = requests.request(method, url, headers=headers, **kwargs)
    
    if response.status_code == 429:
        retry_after = response.headers.get("Retry-After", "unknown")
        print(f"Rate limited. Retry after: {retry_after}")
        sys.exit(1)
    
    response.raise_for_status()
    return response.json()


def list_inboxes(limit=10):
    """List all inboxes"""
    result = make_request("GET", "/inboxes", params={"limit": limit})
    print(json.dumps(result, indent=2))
    return result


def get_inbox(inbox_id):
    """Get inbox details"""
    result = make_request("GET", f"/inboxes/{inbox_id}")
    print(json.dumps(result, indent=2))
    return result


def send_message(inbox_id, to, subject=None, text=None, html=None, cc=None, bcc=None):
    """Send an email message"""
    payload = {"to": to}
    if subject:
        payload["subject"] = subject
    if text:
        payload["text"] = text
    if html:
        payload["html"] = html
    if cc:
        payload["cc"] = cc
    if bcc:
        payload["bcc"] = bcc
    
    result = make_request("POST", f"/inboxes/{inbox_id}/messages/send", json=payload)
    print(json.dumps(result, indent=2))
    return result


def list_messages(inbox_id, limit=10, include_spam=False, include_trash=False):
    """List messages in an inbox"""
    params = {"limit": limit}
    if include_spam:
        params["include_spam"] = True
    if include_trash:
        params["include_trash"] = True
    
    result = make_request("GET", f"/inboxes/{inbox_id}/messages", params=params)
    print(json.dumps(result, indent=2))
    return result


def get_message(inbox_id, message_id):
    """Get full message details"""
    result = make_request("GET", f"/inboxes/{inbox_id}/messages/{message_id}")
    print(json.dumps(result, indent=2))
    return result


def reply_to_message(inbox_id, message_id, text=None, subject=None):
    """Reply to a message"""
    payload = {}
    if text:
        payload["text"] = text
    if subject:
        payload["subject"] = subject
    
    result = make_request("POST", f"/inboxes/{inbox_id}/messages/{message_id}/reply", json=payload)
    print(json.dumps(result, indent=2))
    return result


def delete_message(inbox_id, message_id):
    """Delete a message"""
    result = make_request("DELETE", f"/inboxes/{inbox_id}/messages/{message_id}")
    print(f"Message {message_id} deleted")
    return result


def delete_inbox(inbox_id):
    """Delete an inbox"""
    result = make_request("DELETE", f"/inboxes/{inbox_id}")
    print(f"Inbox {inbox_id} deleted")
    return result


def main():
    parser = argparse.ArgumentParser(description="AgentMail CLI Helper")
    subparsers = parser.add_subparsers(dest="command", help="Available commands")
    
    # List inboxes
    p_list = subparsers.add_parser("list-inboxes", help="List all inboxes")
    p_list.add_argument("--limit", type=int, default=10, help="Number of inboxes to list")
    
    # Get inbox
    p_get = subparsers.add_parser("get-inbox", help="Get inbox details")
    p_get.add_argument("inbox_id", help="Inbox ID")
    
    # Send message
    p_send = subparsers.add_parser("send", help="Send an email")
    p_send.add_argument("inbox_id", help="Inbox ID to send from")
    p_send.add_argument("--to", required=True, help="Recipient email address")
    p_send.add_argument("--subject", default="", help="Email subject")
    p_send.add_argument("--text", default="", help="Plain text body")
    p_send.add_argument("--html", default="", help="HTML body")
    p_send.add_argument("--cc", help="CC recipients (comma-separated)")
    p_send.add_argument("--bcc", help="BCC recipients (comma-separated)")
    
    # List messages
    p_msgs = subparsers.add_parser("list-messages", help="List messages in an inbox")
    p_msgs.add_argument("inbox_id", help="Inbox ID")
    p_msgs.add_argument("--limit", type=int, default=10, help="Number of messages")
    p_msgs.add_argument("--include-spam", action="store_true", help="Include spam")
    p_msgs.add_argument("--include-trash", action="store_true", help="Include trash")
    
    # Get message
    p_get_msg = subparsers.add_parser("get-message", help="Get message details")
    p_get_msg.add_argument("inbox_id", help="Inbox ID")
    p_get_msg.add_argument("message_id", help="Message ID")
    
    # Reply to message
    p_reply = subparsers.add_parser("reply", help="Reply to a message")
    p_reply.add_argument("inbox_id", help="Inbox ID")
    p_reply.add_argument("message_id", help="Message ID to reply to")
    p_reply.add_argument("--text", required=True, help="Reply text")
    p_reply.add_argument("--subject", help="Reply subject (optional)")
    
    # Delete message
    p_del_msg = subparsers.add_parser("delete-message", help="Delete a message")
    p_del_msg.add_argument("inbox_id", help="Inbox ID")
    p_del_msg.add_argument("message_id", help="Message ID")
    
    # Delete inbox
    p_del_inbox = subparsers.add_parser("delete-inbox", help="Delete an inbox")
    p_del_inbox.add_argument("inbox_id", help="Inbox ID")
    
    args = parser.parse_args()
    
    if args.command == "list-inboxes":
        list_inboxes(limit=args.limit)
    elif args.command == "get-inbox":
        get_inbox(args.inbox_id)
    elif args.command == "send":
        cc = args.cc.split(",") if args.cc else None
        bcc = args.bcc.split(",") if args.bcc else None
        send_message(
            args.inbox_id,
            to=args.to,
            subject=args.subject,
            text=args.text,
            html=args.html,
            cc=cc,
            bcc=bcc
        )
    elif args.command == "list-messages":
        list_messages(
            args.inbox_id,
            limit=args.limit,
            include_spam=args.include_spam,
            include_trash=args.include_trash
        )
    elif args.command == "get-message":
        get_message(args.inbox_id, args.message_id)
    elif args.command == "reply":
        reply_to_message(args.inbox_id, args.message_id, text=args.text, subject=args.subject)
    elif args.command == "delete-message":
        delete_message(args.inbox_id, args.message_id)
    elif args.command == "delete-inbox":
        delete_inbox(args.inbox_id)
    else:
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()
