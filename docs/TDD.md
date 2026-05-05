# Technical Design Document
## Knowledge Database for Social Media Listening

**Version:** 1.0 | **Date:** 2026-05-04 | **Status:** Draft

---

## 1. System Overview

A pipeline that ingests posts + comments from Threads and X, classifies and tags them, stores structured data optimized for search, and surfaces marketing insights (trends, pain points, emotional patterns).

**Primary use case:** Marketing team queries "what are users saying about [topic] in [date range]?" and gets categorized, actionable results.

**Scale assumptions (v1):** ~10K posts/day, 2 platforms, single-region, 1–5 concurrent users querying.

---

## 2. Architecture (High-Level)

```
┌─────────────────────────────────────────────────────────────┐
│                      COLLECTION LAYER                        │
│  ┌──────────────┐    ┌──────────────┐    ┌───────────────┐  │
│  │ Threads      │    │  X Scraper   │    │  Scheduler    │  │
│  │ Scraper      │    │  (Playwright)│    │  (cron/queue) │  │
│  └──────┬───────┘    └──────┬───────┘    └───────┬───────┘  │
└─────────┼──────────────────┼────────────────────┼───────────┘
          └──────────────────▼────────────────────┘
                    ┌─────────────────┐
                    │   Raw Queue     │  (dedup + buffer)
                    └────────┬────────┘
                             │
┌────────────────────────────▼────────────────────────────────┐
│                    PROCESSING LAYER                          │
│  ┌─────────────┐   ┌──────────────┐   ┌──────────────────┐  │
│  │  Cleaner    │ → │  Classifier  │ → │  Tagger          │  │
│  │  (normalize)│   │  (LLM/rules) │   │  (keyword + AI)  │  │
│  └─────────────┘   └──────────────┘   └──────────────────┘  │
└─────────────────────────────────────────────────────────────┘
                             │
┌────────────────────────────▼────────────────────────────────┐
│                      STORAGE LAYER                           │
│  ┌──────────────────────┐    ┌──────────────────────────┐   │
│  │  PostgreSQL          │    │  pgvector                │   │
│  │  posts, comments,    │    │  embeddings for          │   │
│  │  tags, metadata      │    │  semantic search         │   │
│  └──────────────────────┘    └──────────────────────────┘   │
└─────────────────────────────────────────────────────────────┘
                             │
┌────────────────────────────▼────────────────────────────────┐
│                    QUERY + INSIGHT LAYER                     │
│  ┌──────────────┐   ┌──────────────┐   ┌──────────────────┐ │
│  │  REST API    │   │  Search      │   │  Insight Engine  │ │
│  │  (FastAPI)   │   │  (keyword +  │   │  (aggregations,  │ │
│  │              │   │   semantic)  │   │   trend reports) │ │
│  └──────────────┘   └──────────────┘   └──────────────────┘ │
└─────────────────────────────────────────────────────────────┘
```

---

## 3. Data Flow

```
1. Scheduler triggers scraper (platform, keywords, date range, max_posts)
   │
2. Scraper fetches posts + comments → raw JSON
   │
3. Dedup check (hash of platform + post_id) → skip if exists
   │
4. Cleaner: strip HTML, normalize whitespace, detect language
   │
5. Classifier: emotion, intent, topic → structured labels
   │
6. Tagger: keyword match + LLM-generated tags
   │
7. Write to PostgreSQL (structured) + embed text → vector store
   │
8. Query API serves search, filter, and insight requests
```

### Data Model (core tables)

```sql
posts        (id, platform, post_id, author, text_clean, text_raw,
              lang, created_at, scraped_at, likes, reposts, url)

comments     (id, post_id FK, comment_id, author, text_clean,
              text_raw, created_at, likes)

labels       (id, post_id FK, type ENUM[emotion,intent,topic],
              value, confidence, model_version)

tags         (id, post_id FK, tag, source ENUM[keyword,ai])

scrape_jobs  (id, platform, query, date_from, date_to, max_posts,
              status, created_at, completed_at, post_count)
```

---

## 4. Proposed Approaches

### A. Scraping

| Approach | Description |
|----------|-------------|
| **Headless Browser** (Playwright) | Simulate real user, intercept GraphQL/XHR responses |
| **Official API** | X API v2 (paid), Threads API (limited public) |
| **Third-party Services** | Apify, ScrapingBee, Brightdata |

### B. Classification

| Approach | Description |
|----------|-------------|
| **Rule-based** | Keyword lists, regex, lexicon (e.g. AFINN, Thai NRC) |
| **ML Model** | Fine-tuned BERT/WangchanBERTa (Thai), HuggingFace |
| **LLM (Claude API)** | Prompt-based classification, zero-shot or few-shot |

### C. Storage

| Approach | Description |
|----------|-------------|
| **PostgreSQL only** | Full-text search with `tsvector`, JSONB for metadata |
| **PostgreSQL + pgvector** | Add vector column, semantic search in same DB |
| **PostgreSQL + Qdrant** | Dedicated vector DB, better scale for embeddings |
| **MongoDB** | Flexible schema, less relational overhead |

### D. Search

| Approach | Description |
|----------|-------------|
| **Keyword (SQL LIKE / tsvector)** | Exact/partial match, fast, predictable |
| **Semantic (vector similarity)** | Find conceptually similar posts, handles synonyms |
| **Hybrid** | Keyword pre-filter → semantic re-rank |

---

## 5. Comparison Tables

### Scraping

| Criteria | Headless Browser | Official API | Third-party |
|----------|-----------------|--------------|-------------|
| Ease of impl | Medium | Easy | Easy |
| Scalability | Low–Medium | High | High |
| Reliability | Fragile (DOM changes) | Stable | Stable |
| Cost | Low (infra only) | $100–500+/mo | $50–300+/mo |
| Auth required | Cookies only | OAuth tokens | API key |
| Rate limit risk | High | Built-in limits | Managed |

### Classification

| Criteria | Rule-based | ML Model | LLM (Claude) |
|----------|------------|----------|--------------|
| Ease of impl | High | Low | High |
| Accuracy (Thai) | Low–Medium | High (if fine-tuned) | High |
| Scalability | Very High | High | Medium (latency+cost) |
| Cost | Negligible | GPU / infra | ~$0.003/post |
| Maintenance | Manual updates | Retraining pipeline | Prompt tuning |
| Zero-shot | No | No | Yes |

### Storage

| Criteria | Postgres only | Postgres + pgvector | Postgres + Qdrant |
|----------|--------------|--------------------|--------------------|
| Ease of impl | High | High | Medium |
| Semantic search | No | Yes | Yes |
| Scale (vectors) | Low | Medium (~1M rows) | High (10M+) |
| Ops complexity | Low | Low | Medium (extra service) |
| Cost | Low | Low | Low–Medium |

### Search

| Criteria | Keyword | Semantic | Hybrid |
|----------|---------|----------|--------|
| Accuracy (exact) | High | Medium | High |
| Accuracy (concept) | Low | High | High |
| Latency | <50ms | 100–300ms | 150–400ms |
| Complexity | Low | Medium | High |

---

## 6. Recommended Approach

### Scraping → Headless Browser (Playwright) + cookie auth

Threads and X block unauthenticated API access at scale. Playwright with session cookies (existing approach) is the practical choice. X API v2 is cost-prohibitive for exploration; add it later if volume justifies it.

### Classification → LLM (Claude API) with caching

Thai-language content with mixed emotion/intent labels is a poor fit for rule-based. Fine-tuning requires labeled data you don't have yet. Claude handles Thai zero-shot with high accuracy. Use prompt caching + batch mode to keep cost under $5/10K posts.

### Storage → PostgreSQL + pgvector

Single service, sufficient for <1M posts, team already familiar with SQL. pgvector handles semantic search without a separate Qdrant instance. Migrate to Qdrant only if embedding queries exceed ~2s at scale.

### Search → Hybrid (keyword filter + semantic re-rank)

Marketing queries are typically keyword-anchored ("ปวดหัว", "ไม่พอใจ") but benefit from semantic grouping. Start with `tsvector` for recall, re-rank top 50 results by cosine similarity.

---

## 7. Key Design Decisions

**1. Scrape by `post_id` hash for dedup, not URL**
URLs on Threads/X change (redirects, short links). `platform + native_post_id` is the stable key.

**2. Store `text_raw` alongside `text_clean`**
Classification runs on clean text; audit/debugging needs raw. Never overwrite raw.

**3. Async processing pipeline, not synchronous**
Scrape → queue → process. Scraper should not block on classification. Use Celery + Redis or a simple SQLite-backed job queue for v1.

**4. Versioned labels**
Classification model improves over time. Store `model_version` on every label row so you can re-classify historical data and compare.

**5. Configurable scrape jobs via API, not hardcoded**
`POST /jobs` with `{platform, query, date_from, date_to, max_posts}`. Enables non-engineer marketing users to trigger collections.

---

## 8. Trade-offs / Risks

| Risk | Impact | Mitigation |
|------|--------|------------|
| Threads/X DOM changes breaking scrapers | High | Pin to GraphQL endpoint interception (more stable than DOM selectors); monitor scrape success rate |
| Cookie expiry causing silent auth failures | High | Validate cookie before each job; alert on >10% empty-result runs |
| LLM classification cost at scale | Medium | Batch API + prompt caching; cache results by `hash(text_clean)` to avoid re-classifying duplicates |
| Thai text normalization inconsistency | Medium | Standardize with `pythainlp` before hashing/storing; affects dedup and search quality |
| No official API = Terms of Service risk | Medium | Rate-limit aggressively (2–5 req/sec), don't scrape at scale publicly |
| Cold-start: no labeled data for evaluation | Medium | Sample 200 posts manually, benchmark LLM labels vs human → establish baseline before v1 launch |

---

## 9. Future Improvements

1. **X API v2 integration** — when data volume justifies the cost; use as complement to scraping for historical data
2. **Named Entity Recognition** — extract brands, products, people from posts (Thai NER via WangchanBERTa)
3. **Dashboard UI** — Grafana or custom React dashboard over the query API
4. **Webhook alerts** — trigger notification when a keyword spikes >2σ above baseline
5. **Competitor tracking** — extend scrape jobs to monitor specific accounts, not just keywords
6. **Migrate to Qdrant** — when posts exceed 500K and pgvector query latency exceeds 500ms
