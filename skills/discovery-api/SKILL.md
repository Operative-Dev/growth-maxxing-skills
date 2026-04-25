# Discovery API - Trending Content Discovery

Discover trending TikTok content for brands, trigger Fresh Finds discovery, and regenerate search terms from brand guides.

## When to Use

- When you need to discover trending TikTok content for a brand
- When you need to trigger AI-powered content discovery (Fresh Finds)
- When you need to get discovered trending videos for a brand
- When you need to regenerate search terms from updated brand guides

## When NOT to Use

- For video generation → Use `video-api` skill
- For brand profile management → Use `brand-api` or `supabase-api`
- For content cloning → Use `video-api` skill

## Base URL

`http://localhost:8000` (local) / `http://88.198.39.45` (production)

## Authentication

```bash
Authorization: Bearer $VIDEO_API_KEY
# OR
X-API-Key: $VIDEO_API_KEY
```

## Endpoints

### POST /api/v1/trigger-fresh-finds
Trigger AI-powered TikTok content discovery for a brand.

**Request:**
```json
{
  "brandSlug": "my-brand",
  "searchTerms": ["fitness motivation", "workout tips"],
  "count": 20
}
```

**Parameters:**
- `brandSlug` (required): Client/brand slug (e.g., 'woz', 'hexbook')
- `searchTerms` (optional): Override search terms (if not provided, fetches from database)
- `count` (default 20): Number of videos to discover

**Response:**
```json
{
  "success": true,
  "videosFound": 15,
  "searchTermsUsed": ["fitness motivation", "workout tips", "gym routine"],
  "durationMs": 45000,
  "error": null
}
```

**Notes:**
- If `searchTerms` not provided, fetches from `brand_search_terms` table
- Uses AI to expand and refine search terms
- Results stored in `brand_content` table
- May return fewer videos than requested due to filtering

### GET /api/v1/trending/{brand_slug}
Get discovered trending videos for a brand.

**Query Parameters:**
- `limit` (default 50, max 200): Number of videos to return
- `offset` (default 0): Offset for pagination

**Response:**
```json
{
  "brandSlug": "my-brand",
  "total": 150,
  "limit": 50,
  "offset": 0,
  "videos": [
    {
      "id": "content-uuid",
      "brandSlug": "my-brand",
      "tiktokUrl": "https://tiktok.com/@user/video/123456",
      "externalId": "123456",
      "creatorUsername": "fitness_guru",
      "caption": "Best workout tips for beginners! #fitness #workout",
      "likes": 15000,
      "views": 150000,
      "comments": 500,
      "shares": 1200,
      "saves": 800,
      "durationS": 45.5,
      "thumbnailUrl": "https://...",
      "searchQuery": "fitness motivation",
      "foundAt": "2026-04-25T10:00:00Z"
    }
  ]
}
```

**Notes:**
- Sorted by engagement rate, then likes, then found date
- Automatically filters videos containing blacklisted keywords (from `clients.keyword_blacklist`)
- Returns up to `limit` videos after filtering
- Use `offset` to paginate through large result sets

### POST /api/v1/regenerate-search-terms
Regenerate TikTok search terms from brand guide.

**Request:**
```json
{
  "brandSlug": "my-brand",
  "brandGuideMd": "# Brand Guide\n\n## Overview\nFitness brand...",
  "voiceMd": "# Voice Guide\n\nTone: Energetic and motivational..."
}
```

**Parameters:**
- `brandSlug` (required): Client/brand slug
- `brandGuideMd` (optional): Brand guide markdown (fetched from DB if not provided)
- `voiceMd` (optional): Voice guide markdown

**Response:**
```json
{
  "success": true,
  "termsGenerated": 15,
  "newTerms": [
    "fitness motivation",
    "workout tips",
    "gym routine",
    "healthy lifestyle",
    "exercise at home"
  ],
  "error": null
}
```

**Notes:**
- Uses Kimi K2.5 to analyze brand guide and generate relevant TikTok search terms
- Saves results to `brand_search_terms` table
- Overwrites existing terms for the brand
- If `brandGuideMd` not provided, fetches from `clients.brand_guide_md`

## Common Patterns

### Pattern 1: Full Discovery Flow

```bash
# Step 1: Regenerate search terms from brand guide
curl -X POST http://localhost:8000/api/v1/regenerate-search-terms \
  -H "Authorization: Bearer $VIDEO_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "brandSlug": "my-brand"
  }'

# Step 2: Trigger Fresh Finds discovery
curl -X POST http://localhost:8000/api/v1/trigger-fresh-finds \
  -H "Authorization: Bearer $VIDEO_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "brandSlug": "my-brand",
    "count": 50
  }'

# Step 3: Get discovered videos
curl "http://localhost:8000/api/v1/trending/my-brand?limit=20" \
  -H "Authorization: Bearer $VIDEO_API_KEY" \
  | jq '.videos | sort_by(.likes) | reverse | .[0:5]'
```

### Pattern 2: Custom Search Terms

```bash
# Trigger discovery with custom terms
curl -X POST http://localhost:8000/api/v1/trigger-fresh-finds \
  -H "Authorization: Bearer $VIDEO_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "brandSlug": "my-brand",
    "searchTerms": ["yoga for beginners", "meditation techniques", "mindfulness"],
    "count": 30
  }'
```

### Pattern 3: Monitor Discovery Results

```bash
# Get videos with high engagement
BRAND="my-brand"
curl "http://localhost:8000/api/v1/trending/$BRAND?limit=100" \
  -H "Authorization: Bearer $VIDEO_API_KEY" \
  | jq '.videos | map(select(.views > 100000)) | sort_by(.engagement_rate) | reverse'
```

## Data Flow

```
Brand Guide → Search Terms → Discovery → brand_content Table → Trending API
     ↓              ↓              ↓
  Kimi K2.5    AI Expansion    ScrapeCreators
```

## Database Tables

### brand_search_terms

| Column | Description |
|--------|-------------|
| `brand_slug` | Brand identifier |
| `client_id` | Associated client |
| `terms` | JSON array of search terms |
| `generated_at` | When terms were generated |
| `model` | AI model used |
| `brand_guide_hash` | Hash of source brand guide |

### brand_content

| Column | Description |
|--------|-------------|
| `id` | Content UUID |
| `brand_slug` | Brand identifier |
| `tiktok_url` | Original TikTok URL |
| `external_id` | TikTok video ID |
| `creator_username` | TikTok creator |
| `caption` | Video caption |
| `likes`, `views`, `comments`, `shares`, `saves` | Engagement metrics |
| `engagement_rate` | Calculated engagement |
| `duration_s` | Video duration |
| `thumbnail_url` | Preview image |
| `search_query` | Search term that found this |
| `found_at` | Discovery timestamp |
| `is_active` | Whether available for use |

## Keyword Blacklist

Brands can define blacklisted keywords in `clients.keyword_blacklist`. Videos containing these keywords in caption, creator username, display name, hashtags, or search query are automatically filtered from results.

Example blacklist:
```json
["spam", "scam", "inappropriate"]
```

## Error Handling

### Common Errors

| Status | Error | Cause |
|--------|-------|-------|
| 400 | `bad_request` | Invalid brand slug or parameters |
| 404 | `not_found` | Brand not found |
| 500 | `internal_error` | AI service or database error |
| 502 | `bad_gateway` | Supabase request failed |

### Error Response

```json
{
  "success": false,
  "error": "No search terms found for this brand",
  "videosFound": 0,
  "searchTermsUsed": [],
  "durationMs": 150
}
```

## API Features (inherited from video-api)

### Rate Limiting
Discovery endpoints are **heavy tier** — 60 requests/minute per API key.
- `POST /api/v1/trigger-fresh-finds` — heavy
- `GET /api/v1/trending/{brand_slug}` — heavy
- `POST /api/v1/regenerate-search-terms` — light (300/min)
- Check `X-RateLimit-Remaining` header; on 429, read `Retry-After` and wait.

### Request IDs
Every response includes `X-Request-Id` header (8 chars).

### Pagination
`GET /api/v1/trending/{brand_slug}` supports `offset` parameter for pagination.

### Error Format
All errors return structured envelopes:
```json
{ "error": { "code": "BAD_REQUEST", "message": "...", "retryable": false, "request_id": "abc12345" } }
```

## Rate Limits

Discovery operations are resource-intensive:
- Fresh Finds: Rate limited by ScrapeCreators API + Video API heavy tier (60/min)
- Search term generation: Rate limited by Kimi K2.5
- Trending fetch: Video API heavy tier (60/min), use `offset` for pagination

## Related Skills

- [[supabase-api]] - For direct database access to brand_content
- [[video-api]] - For cloning discovered videos
- [[brand-api]] - For brand profile management
