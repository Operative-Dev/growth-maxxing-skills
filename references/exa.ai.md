# Exa API Reference Guide

> **Canonical reference:** https://docs.exa.ai/reference/search-api-guide-for-coding-agents
>
> If anything below looks outdated or contradicts real API behavior, fetch that URL — it is the source of truth for search types, parameters, and response shape.

---

## Our Configuration

| Setting | Value |
|---------|-------|
| Coding Tool | OpenClaw |
| Framework | JavaScript |
| Use Case | News monitoring / hot topic discovery |
| Search Type | Auto - Balanced relevance and speed (default) |
| Content | Highlights |

**Project Description:** Find hot topics in various niches to create AI generated UGC content for brands.

---

## API Key

```bash
export EXA_API_KEY="YOUR_API_KEY"
```

Stored in `~/.env.local` as `EXA_API_KEY`.

---

## Quick Start (JavaScript)

```bash
npm install exa-js
```

```javascript
import Exa from "exa-js";

const exa = new Exa(process.env.EXA_API_KEY);

const results = await exa.search("OpenAI announcements", {
  type: "auto",
  numResults: 10,
  category: "news",
  contents: { highlights: true }
});

results.results.forEach(result => {
  console.log(result.title, result.url);
});
```

---

## Search Type Reference

| Type | Best For | Latency |
|------|----------|---------|
| `auto` | Most queries — balanced | ~1s |
| `fast` | Latency-sensitive | ~450ms |
| `instant` | Chat, voice, quick lookups | ~250ms |
| `deep-lite` | Cheaper synthesis | 4s |
| `deep` | Research, thorough results | 4-15s |
| `deep-reasoning` | Complex multi-step reasoning | 12-40s |

---

## Structured Outputs (outputSchema)

`outputSchema` works on **every** search type. Returns structured JSON in `output.content` with field-level citations in `output.grounding`.

```javascript
const results = await exa.search("articles about GPUs", {
  type: "auto",
  outputSchema: {
    type: "object",
    description: "Companies mentioned in articles",
    required: ["companies"],
    properties: {
      companies: {
        type: "array",
        items: {
          type: "object",
          required: ["name"],
          properties: {
            name: { type: "string" },
            description: { type: "string" }
          }
        }
      }
    }
  },
  contents: { highlights: true }
});

console.log(results.output.content);   // structured JSON
console.log(results.output.grounding); // citations
```

---

## Content Configuration

```json
{
  "contents": {
    "highlights": true
  }
}
```

| Mode | Config | Best For |
|------|--------|----------|
| Highlights | `"highlights": true` | Token-efficient excerpts |
| Text | `"text": {"maxCharacters": 20000}` | Full content, RAG |
| Summary | `"summary": true` | LLM-written summary per result |

### Tuning knobs
- **`text.verbosity`** — `"compact"` (default) or `"full"`
- **`text.maxCharacters`** — hard cap on text length
- **`contents.maxAgeHours`** — 0 = always livecrawl, 24 = daily fresh

---

## News Search

```javascript
await exa.search("OpenAI announcements", {
  category: "news",
  type: "auto",
  numResults: 10,
  contents: { highlights: true }
});
```

Tip: Use `contents.maxAgeHours: 0` for breaking news.

---

## Domain Filtering

```json
{
  "includeDomains": ["arxiv.org", "github.com"],
  "excludeDomains": ["pinterest.com"]
}
```

---

## Content Freshness (maxAgeHours)

| Value | Behavior |
|-------|----------|
| 24 | Livecrawl if cached > 24h old |
| 1 | Near real-time |
| 0 | Always livecrawl |
| -1 | Cache only |
| omit | Default (recommended) |

---

## Endpoints

| Endpoint | Description |
|----------|-------------|
| `/search` | Find + optionally retrieve content |
| `/contents` | Get content for URLs you already have |

### `/contents` — Extract Known URLs

```javascript
const results = await exa.getContents(
  ["https://example.com/article"],
  { highlights: true }
);
```

---

## Common Mistakes to Avoid

- `useAutoprompt` → **deprecated**, remove it
- `includeUrls`/`excludeUrls` → **do not exist**. Use `includeDomains`/`excludeDomains`
- `text`, `summary`, `highlights` at top level of `/search` → **must be inside `contents`**
- `livecrawl: "always"` → **deprecated**. Use `contents.maxAgeHours: 0`
- `excludeDomains` + `category: "company" | "people"` → **400 error**

---

## Resources

- Docs: https://exa.ai/docs
- Dashboard: https://dashboard.exa.ai
- API Status: https://status.exa.ai
- MCP: https://docs.exa.ai/reference/exa-mcp
