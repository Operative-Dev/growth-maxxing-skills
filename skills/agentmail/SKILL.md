# AgentMail Skill

Manage email communications programmatically using AgentMail API.

## Description

Send and receive emails, manage inboxes, list messages, and handle attachments via the AgentMail API.

## Credentials

Store your AgentMail API key in `AGENTMAIL.md` at workspace root or in `.env.local`:

```
AGENTMAIL_API_KEY=am_us_xxx
```

## Base URL

```
https://api.agentmail.to/v0/
```

## Authentication

All requests use Bearer token authentication:
```
Authorization: Bearer <api_key>
```

## Endpoints

### List Inboxes
- **Method:** GET
- **URL:** `/inboxes`
- **Description:** List all inboxes for the account
- **Query params:** limit, page_token, ascending

### Get Inbox
- **Method:** GET
- **URL:** `/inboxes/{inbox_id}`
- **Description:** Get details for a specific inbox

### Create Inbox
- **Method:** POST
- **URL:** `/inboxes`
- **Description:** Create a new inbox
- **Body:** display_name (optional), client_id (optional)

### Send Message
- **Method:** POST
- **URL:** `/inboxes/{inbox_id}/messages/send`
- **Description:** Send an email from an inbox
- **Body:**
  - `to` (required): string or array of recipient addresses
  - `subject` (optional): string
  - `text` (optional): plain text body
  - `html` (optional): HTML body
  - `cc`, `bcc` (optional): string or array
  - `reply_to` (optional): string or array
  - `attachments` (optional): array of attachment objects
  - `headers` (optional): object with custom headers

### List Messages
- **Method:** GET
- **URL:** `/inboxes/{inbox_id}/messages`
- **Description:** List messages in an inbox
- **Query params:** limit, page_token, labels, before, after, ascending, include_spam, include_blocked, include_trash

### Get Message
- **Method:** GET
- **URL:** `/inboxes/{inbox_id}/messages/{message_id}`
- **Description:** Get full message details including body

### Get Raw Message
- **Method:** GET
- **URL:** `/inboxes/{inbox_id}/messages/{message_id}/raw`
- **Description:** Get raw RFC 5322 message

### Reply to Message
- **Method:** POST
- **URL:** `/inboxes/{inbox_id}/messages/{message_id}/reply`
- **Description:** Reply to a message
- **Body:** subject, text, html, cc, bcc, attachments

### Reply All
- **Method:** POST
- **URL:** `/inboxes/{inbox_id}/messages/{message_id}/reply-all`
- **Description:** Reply to all recipients

### Forward Message
- **Method:** POST
- **URL:** `/inboxes/{inbox_id}/messages/{message_id}/forward`
- **Description:** Forward a message

### Delete Inbox
- **Method:** DELETE
- **URL:** `/inboxes/{inbox_id}`
- **Description:** Delete an inbox

### Delete Message
- **Method:** DELETE
- **URL:** `/inboxes/{inbox_id}/messages/{message_id}`
- **Description:** Delete a message

## Python SDK

Install: `pip install agentmail`

```python
from agentmail import AgentMail

client = AgentMail(api_key="YOUR_API_KEY")

# List inboxes
inboxes = client.inboxes.list()

# Send message
response = client.inboxes.messages.send(
    inbox_id="inbox_abc123",
    to="recipient@example.com",
    subject="Hello",
    text="This is the email body"
)

# List messages
messages = client.inboxes.messages.list(inbox_id="inbox_abc123")

# Get message
message = client.inboxes.messages.get(
    inbox_id="inbox_abc123",
    message_id="msg_xyz789"
)
```

## Node.js SDK

Install: `npm install agentmail`

```javascript
import { AgentMailClient } from "agentmail";

const client = new AgentMailClient({
    apiKey: "YOUR_API_KEY",
});

// List inboxes
const inboxes = await client.inboxes.list();

// Send message
const response = await client.inboxes.messages.send("inbox_id", {
    to: "recipient@example.com",
    subject: "Hello",
    text: "This is the email body"
});

// List messages
const messages = await client.inboxes.messages.list("inbox_id");
```

## cURL Examples

### List Inboxes
```bash
curl -X GET "https://api.agentmail.to/v0/inboxes" \
  -H "Authorization: Bearer $AGENTMAIL_API_KEY"
```

### Send Message
```bash
curl -X POST "https://api.agentmail.to/v0/inboxes/inbox_abc123/messages/send" \
  -H "Authorization: Bearer $AGENTMAIL_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "to": "recipient@example.com",
    "subject": "Hello",
    "text": "This is the email body"
  }'
```

### List Messages
```bash
curl -X GET "https://api.agentmail.to/v0/inboxes/inbox_abc123/messages?limit=10" \
  -H "Authorization: Bearer $AGENTMAIL_API_KEY"
```

### Get Message
```bash
curl -X GET "https://api.agentmail.to/v0/inboxes/inbox_abc123/messages/msg_xyz789" \
  -H "Authorization: Bearer $AGENTMAIL_API_KEY"
```

## Attachments

Attachments can be sent using either `content` (base64 encoded) or `url` (public URL):

```json
{
  "attachments": [
    {
      "filename": "document.pdf",
      "content_type": "application/pdf",
      "content_disposition": "attachment",
      "content": "base64_encoded_content_here"
    }
  ]
}
```

## Rate Limits

Check API response headers for rate limit information. Handle 429 responses by respecting `Retry-After` header.

## Error Handling

Common error responses:
- **400**: Validation error (check request body)
- **403**: Forbidden (invalid API key or permissions)
- **404**: Not found (invalid inbox_id or message_id)
- **429**: Rate limited (wait and retry)

## Docs

- Full API reference: https://docs.agentmail.to/api-reference
- OpenAPI spec: https://docs.agentmail.to/openapi.json
- Python SDK: https://github.com/agentmail-to/agentmail-python
- Node SDK: https://github.com/agentmail-to/agentmail-node
