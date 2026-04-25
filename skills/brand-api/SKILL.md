# Brand API - Brand Profile Management

Create and manage brand profiles for consistent video generation with brand voice, style, and guidelines.

## When to Use

- When you need to create a brand profile for video generation
- When you want to store brand voice, tone, and style guidelines
- When you need to associate videos with specific brand identities
- When you want consistent AI-generated content for a brand

## When NOT to Use

- For video generation directly → Use `video-api` or other pipeline skills
- For client/tenant management → Use Supabase API directly
- For influencer management → Use Supabase API directly

## Base URL

`http://localhost:8000` (local) / `http://88.198.39.45` (production)

## Authentication

```bash
Authorization: Bearer $VIDEO_API_KEY
# OR
X-API-Key: $VIDEO_API_KEY
```

**Note:** Brand profiles are scoped to the API key. You can only see/modify brands created with your API key.

## Endpoints

### POST /api/v1/brands
Create a new brand profile.

**Request:**
```json
{
  "brand_id": "my-brand-123",
  "name": "My Brand Name",
  "description": "Brand description for AI context",
  "voice": "professional, friendly, approachable",
  "tone": "casual but authoritative",
  "target_audience": "millennials interested in fitness",
  "content_pillars": ["workout tips", "nutrition advice", "motivation"],
  "visual_style": "bright, energetic, high contrast",
  "color_palette": ["#FF5733", "#33FF57", "#3357FF"],
  "hashtags": ["#fitness", "#health", "#workout"],
  "cta_text": "Follow for more tips!",
  "website_url": "https://mybrand.com",
  "logo_url": "https://storage.com/logo.png"
}
```

**Parameters:**
- `brand_id` (required): Unique identifier for the brand
- `name` (required): Display name
- `description`: Brand description for AI context
- `voice`: Brand voice description
- `tone`: Brand tone guidelines
- `target_audience`: Target audience description
- `content_pillars`: Array of content themes
- `visual_style`: Visual aesthetic description
- `color_palette`: Array of hex color codes
- `hashtags`: Array of hashtags
- `cta_text`: Default call-to-action text
- `website_url`: Brand website
- `logo_url`: Brand logo URL

**Response (201 Created):**
```json
{
  "brand_id": "my-brand-123",
  "name": "My Brand Name",
  "description": "Brand description for AI context",
  "voice": "professional, friendly, approachable",
  "tone": "casual but authoritative",
  "target_audience": "millennials interested in fitness",
  "content_pillars": ["workout tips", "nutrition advice", "motivation"],
  "visual_style": "bright, energetic, high contrast",
  "color_palette": ["#FF5733", "#33FF57", "#3357FF"],
  "hashtags": ["#fitness", "#health", "#workout"],
  "cta_text": "Follow for more tips!",
  "website_url": "https://mybrand.com",
  "logo_url": "https://storage.com/logo.png",
  "created_at": 1234567890.0,
  "updated_at": 1234567890.0
}
```

### GET /api/v1/brands
List all brand profiles for the API key.

**Query Parameters:**
- `limit` (default 50, max 200): Number of brands to return
- `offset` (default 0): Offset for pagination

**Response:**
```json
{
  "brands": [
    {
      "brand_id": "my-brand-123",
      "name": "My Brand Name",
      "description": "...",
      "voice": "...",
      "tone": "...",
      "target_audience": "...",
      "content_pillars": [...],
      "visual_style": "...",
      "color_palette": [...],
      "hashtags": [...],
      "cta_text": "...",
      "website_url": "...",
      "logo_url": "...",
      "created_at": 1234567890.0,
      "updated_at": 1234567890.0
    }
  ],
  "total": 1,
  "pagination": {
    "total": 1,
    "limit": 50,
    "offset": 0,
    "has_more": false
  }
}
```

### GET /api/v1/brands/{brand_id}
Get a specific brand profile.

**Response:** Single brand object (same structure as POST response)

### PUT /api/v1/brands/{brand_id}
Update (replace) a brand profile.

**Request:** Full brand profile (same as POST)

**Note:** The `brand_id` in the URL must match the `brand_id` in the body.

**Response:** Updated brand object

### DELETE /api/v1/brands/{brand_id}
Delete a brand profile.

**Response:** 204 No Content

## Common Patterns

### Pattern 1: Create Brand and Use for Video

```bash
# Create brand profile
curl -X POST http://localhost:8000/api/v1/brands \
  -H "Authorization: Bearer $VIDEO_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "brand_id": "fitness-coach",
    "name": "Fitness Coach Pro",
    "voice": "motivational, energetic, supportive",
    "tone": "casual but knowledgeable",
    "target_audience": "fitness enthusiasts aged 25-40",
    "content_pillars": ["workout tips", "nutrition", "motivation"],
    "visual_style": "high energy, bold colors, dynamic",
    "hashtags": ["#fitness", "#workout", "#health"]
  }'

# Use brand in video generation
curl -X POST http://localhost:8000/api/v1/clone \
  -H "Authorization: Bearer $VIDEO_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "video_url": "https://tiktok.com/...",
    "person_ref": "https://...",
    "brand_id": "fitness-coach"
  }'
```

### Pattern 2: List and Update Brand

```bash
# List all brands
curl -H "Authorization: Bearer $VIDEO_API_KEY" \
  http://localhost:8000/api/v1/brands

# Get specific brand
curl -H "Authorization: Bearer $VIDEO_API_KEY" \
  http://localhost:8000/api/v1/brands/fitness-coach

# Update brand
curl -X PUT http://localhost:8000/api/v1/brands/fitness-coach \
  -H "Authorization: Bearer $VIDEO_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "brand_id": "fitness-coach",
    "name": "Fitness Coach Pro",
    "voice": "updated voice description",
    ...
  }'
```

### Pattern 3: Inline Brand vs Stored Brand

```bash
# Option 1: Use stored brand (recommended for reuse)
curl -X POST http://localhost:8000/api/v1/clone \
  -H "Authorization: Bearer $VIDEO_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "video_url": "...",
    "person_ref": "...",
    "brand_id": "my-stored-brand"
  }'

# Option 2: Inline brand (one-time use)
curl -X POST http://localhost:8000/api/v1/clone \
  -H "Authorization: Bearer $VIDEO_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "video_url": "...",
    "person_ref": "...",
    "brand": {
      "brand_id": "temp-brand",
      "name": "Temporary Brand",
      "voice": "casual",
      ...
    }
  }'
```

## Brand Profile Precedence

When multiple brand sources are provided, the order of precedence is:

1. `brand` (inline) - Highest priority
2. `brand_id` (stored profile)
3. `client_slug` (from Supabase clients table)

## Error Handling

### Common Errors

| Status | Error | Cause |
|--------|-------|-------|
| 400 | `bad_request` | brand_id mismatch between URL and body |
| 400 | `brand_already_exists` | Brand ID already taken |
| 404 | `brand_not_found` | Brand doesn't exist |
| 409 | `validation_error` | Invalid brand data |

### Error Response

```json
{
  "error": "brand_already_exists",
  "detail": "Brand with ID 'my-brand' already exists"
}
```

## Related Skills

- [[video-api]] - For using brands in video cloning
- [[shorts-pipeline]] - For using brands in clip extraction
- [[video-analysis]] - For using brands in analysis
- [[supabase-api]] - For client-level brand management (via clients table)
