# Onboarding API - Automated Client Onboarding

Automated customer onboarding that scrapes websites, generates brand guides, creates client records, and discovers initial content.

## When to Use

- When you need to onboard a new client automatically
- When you need to generate brand guides from a website
- When you need to create search terms for a new brand
- When you need to trigger instant content discovery after onboarding

## When NOT to Use

- For manual client creation → Use Supabase API directly
- For brand profile management → Use `brand-api` skill
- For content discovery on existing brands → Use `discovery-api` skill

## Base URL

`http://localhost:8000` (local) / `http://88.198.39.45` (production)

## Authentication

**Service Role Key or API Key:**

```bash
Authorization: Bearer $SUPABASE_SERVICE_ROLE_KEY
# OR
X-API-Key: $VIDEO_API_KEY
```

## Endpoints

### POST /api/v1/auto-onboard
Async onboarding webhook handler.

**Called by:** Supabase database trigger when `onboarding_submissions` row created with `source='onboarding-complete'`.

**Request:**
```json
{
  "type": "onboarding-complete",
  "onboarding_id": "submission-uuid",
  "website_url": "https://example.com",
  "company_name": "Example Inc",
  "company_desc": "We make awesome products",
  "target_audience": "Small businesses",
  "own_channels": [
    {"platform": "tiktok", "handle": "@example"},
    {"platform": "instagram", "handle": "@example"}
  ],
  "email": "contact@example.com",
  "plan": "pro",
  "submitted_at": "2026-04-25T10:00:00Z"
}
```

**Parameters:**
- `type` (required): Must be `"onboarding-complete"`
- `onboarding_id` (required): Submission UUID
- `website_url` (required): Company website to scrape
- `company_name` (required): Company name
- `company_desc`: Company description
- `target_audience`: Target audience description
- `own_channels`: Array of social channels with platform and handle
- `email`: Contact email (used for domain-based client lookup)
- `plan`: Subscription plan
- `submitted_at`: Submission timestamp

**Response:**
```json
{
  "success": true,
  "client_id": "client-uuid",
  "slug": "example-inc",
  "error": "Processing started in background"
}
```

**Background Process:**
1. Scrape website using Firecrawl
2. Generate brand guide and voice guide using Kimi K2.5
3. Create client record in Supabase
4. Generate TikTok search terms
5. Generate 3 AI influencer personas
6. Trigger instant Fresh Finds discovery
7. Send Slack notification

### POST /api/v1/auto-onboard/sync
Synchronous onboarding for testing.

**Same request/response as async endpoint, but processes synchronously.**

**Response (on success):**
```json
{
  "success": true,
  "client_id": "client-uuid",
  "slug": "example-inc",
  "error": null
}
```

**Response (on failure):**
```json
{
  "success": false,
  "client_id": null,
  "slug": null,
  "error": "Website scraping failed: Firecrawl error"
}
```

## Onboarding Flow

```
Submission Created
       ↓
[Database Trigger]
       ↓
Auto-Onboard Endpoint
       ↓
┌─────────────────┐
│ Scrape Website  │ ← Firecrawl API
└────────┬────────┘
         ↓
┌─────────────────┐
│ Generate Guides │ ← Kimi K2.5
│ (Brand + Voice) │
└────────┬────────┘
         ↓
┌─────────────────┐
│ Create Client   │ ← Supabase
└────────┬────────┘
         ↓
┌─────────────────┐
│ Generate Terms  │ ← Kimi K2.5
└────────┬────────┘
         ↓
┌─────────────────┐
│ Gen Influencers │ ← Atlas Cloud
│ (3 personas)    │
└────────┬────────┘
         ↓
┌─────────────────┐
│ Fresh Finds     │ ← ScrapeCreators
│ (Instant)       │
└────────┬────────┘
         ↓
┌─────────────────┐
│ Slack Notify    │
└─────────────────┘
```

## Generated Outputs

### Brand Guide (Markdown)

```markdown
# Brand Guide: Example Inc

## Overview
What the company does, value proposition, target market...

## Brand Personality
- Attribute 1: Description
- Attribute 2: Description
...

## Voice & Tone Guidelines
How the brand communicates...

## Content Pillars
1. Pillar 1: Description
2. Pillar 2: Description
...

## Visual Identity
Style guidelines, colors, imagery...

## Hashtag Strategy
#hashtag1 #hashtag2 #hashtag3

## Competitive Positioning
Key differentiators...
```

### Voice Guide (Markdown)

```markdown
# Voice Guide: Example Inc

## Brand Identity
- Name: Example Inc
- Domain: example.com
- One-liner: ...

## Tone Attributes
1. Attribute: Explanation
2. Attribute: Explanation
...

## Do's and Don'ts
- DO: ...
- DON'T: ...

## Content Themes
1. Theme 1
2. Theme 2

## CTA Style
How to craft calls-to-action...
```

### Search Terms (JSON)

```json
[
  "search term 1",
  "search term 2",
  "search term 3"
]
```

### AI Influencers

Three influencer personas generated:
- Professional headshots using Atlas Cloud
- Names, demographics, niches
- Stored in `influencer_library` table
- Mapped to brand via `brand_influencer_mappings`

## Common Patterns

### Pattern 1: Manual Trigger (Testing)

```bash
# Trigger sync onboarding for testing
curl -X POST http://localhost:8000/api/v1/auto-onboard/sync \
  -H "Authorization: Bearer $SUPABASE_SERVICE_ROLE_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "type": "onboarding-complete",
    "onboarding_id": "test-uuid",
    "website_url": "https://example.com",
    "company_name": "Test Company",
    "company_desc": "A test company",
    "target_audience": "Test audience",
    "email": "test@example.com"
  }'
```

### Pattern 2: Check Onboarding Status

```bash
# Query onboarding_submissions table
psql $SUPABASE_PG_CONN -c "
  SELECT id, onboarding_status, created_client_id, processing_error
  FROM onboarding_submissions
  WHERE id = 'submission-uuid'
"
```

### Pattern 3: View Generated Client

```bash
# Get created client
psql $SUPABASE_PG_CONN -c "
  SELECT slug, name, brand_guide_md, voice_md
  FROM clients
  WHERE slug = 'example-inc'
"
```

## Database Tables

### onboarding_submissions

| Column | Description |
|--------|-------------|
| `id` | Submission UUID |
| `source` | `"onboarding-complete"` |
| `website_url` | Website to scrape |
| `company_name` | Company name |
| `company_desc` | Description |
| `target_audience` | Target audience |
| `own_channels` | JSON array of channels |
| `email` | Contact email |
| `plan` | Subscription plan |
| `onboarding_status` | `pending`, `processing`, `completed`, `failed` |
| `created_client_id` | Created client UUID |
| `processing_error` | Error message if failed |
| `processing_completed_at` | Completion timestamp |

### clients (Created)

| Column | Description |
|--------|-------------|
| `id` | Client UUID |
| `slug` | URL-friendly name |
| `name` | Display name |
| `cta_url` | Website URL |
| `description` | Short description |
| `brand_guide_md` | Full brand guide |
| `voice_md` | Voice/tone guide |
| `brand_guide_updated_at` | When guides were generated |
| `email_domains` | Array of email domains |

### brand_search_terms (Created)

| Column | Description |
|--------|-------------|
| `brand_slug` | Client slug |
| `client_id` | Client UUID |
| `terms` | JSON array of search terms |
| `generated_at` | When generated |
| `model` | AI model used |
| `brand_guide_hash` | Hash of source guide |

### influencer_library (Created)

| Column | Description |
|--------|-------------|
| `id` | Influencer UUID |
| `name` | Full name |
| `image_url` | Portrait URL |
| `niche` | Detected niche |
| `gender` | Gender |
| `age_range` | Age range |
| `source` | `"ai-generated"` |
| `prompt_used` | Generation prompt |
| `model_used` | Atlas model |

## API Features (inherited from video-api)

### Rate Limiting
Auto-onboarding is a **heavy tier** endpoint — 60 requests/minute per API key.
- Check `X-RateLimit-Remaining` header; on 429, read `Retry-After` and wait.

### Request IDs
Every response includes `X-Request-Id` header (8 chars).

### Error Format
All errors return structured envelopes with `code`, `message`, `retryable`, and `request_id` fields.

## Error Handling

### Common Errors

| Stage | Error | Cause |
|-------|-------|-------|
| Scraping | `Firecrawl error` | Website blocked or invalid URL |
| AI Generation | `Kimi API error` | AI service unavailable |
| Client Creation | `Supabase error` | Database constraint violation |
| Influencer Gen | `Atlas API error` | Image generation failed |
| Discovery | `Discovery failed` | ScrapeCreators rate limit |
| Rate Limit | `RATE_LIMITED` | Heavy tier limit exceeded (60/min) |

### Status Tracking

Monitor `onboarding_submissions.onboarding_status`:

| Status | Meaning |
|--------|---------|
| `pending` | Waiting to process |
| `processing` | Currently onboarding |
| `completed` | Successfully onboarded |
| `failed` | Error occurred |

### Partial Success

Some steps may fail but onboarding continues:
- Influencer generation failure → Non-fatal, continues
- Discovery failure → Non-fatal, cron will retry
- Client creation failure → Fatal, stops onboarding

## Environment Variables

Required for full functionality:

| Variable | Purpose |
|----------|---------|
| `SUPABASE_URL` | Database connection |
| `SUPABASE_SERVICE_ROLE_KEY` | Database auth |
| `FIRECRAWL_API_KEY` | Website scraping |
| `ALIBABA_CODING_API_KEY` | AI generation |
| `ATLAS_API_KEY` | Influencer images |
| `SLACK_BOT_TOKEN` | Notifications |

## Related Skills

- [[supabase-api]] - For direct database operations
- [[discovery-api]] - For content discovery
- [[brand-api]] - For brand profile management
