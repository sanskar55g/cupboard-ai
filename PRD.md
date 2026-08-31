# DataChat — Product Requirements Document

| Field | Value |
| :--- | :--- |
| **Product** | DataChat — generic, multi-tenant AI Data Analyst |
| **Version** | 0.1 (draft) |
| **Status** | Draft for review |
| **Last updated** | 2026-08-31 |
| **Stack** | MERN — MongoDB (control plane), Express, React + Vite, Node engine |
| **Language** | JavaScript (ESM) across packages |
| **Target market** | Indian MSME / Udyam-registered organisations, then general |
| **Source material** | Project summary (`Document 5.pdf`), existing Python prototype (`legacy-python/`) |

---

## 1. Overview

### 1.1 Problem

Employees who need data (marketing managers, ops leads, founders) can't write SQL. Every question becomes a ticket to a data person, and the data person becomes a bottleneck. Existing "text-to-SQL" tools fail in a specific, expensive way: **they guess**. Given *"who is our best customer?"*, they silently pick a definition of "best", run it, and return a confident number that nobody can audit.

### 1.2 Solution

A SaaS AI Data Analyst that connects to a company's existing database and answers plain-English questions. Its defining behaviour is that it **refuses to guess**: when a question is ambiguous, it asks a structured, answerable clarifying question — and SQL generation is blocked by the application until every required parameter is resolved.

Two things make it a *product* rather than a demo:

1. **Genericity.** No company-specific logic lives in the engine. Each tenant's schema, business definitions and ambiguity rules are data (a "knowledge pack"), generated automatically from their DDL.
2. **White-label.** Each org's platform UI adopts their brand, derived from their website.

### 1.3 Target users

| Persona | Need | Success looks like |
| :--- | :--- | :--- |
| **Business user** (marketing, ops, founder) | Answers without SQL or a data ticket | Asks a question in chat, gets a table + chart they trust |
| **Org admin** | Connect the DB, control who can query, manage billing | Onboards in one sitting without engineering help |
| **Data owner / DBA** | Guarantee the AI can't damage or exfiltrate data | Read-only user, SELECT-only enforcement, full query audit |
| **Platform operator** (us) | Predictable LLM spend, no trial abuse | Key rotation absorbs rate limits; trials bound to business identity |

### 1.4 Goals / Non-goals

**Goals**
- G1 — Answer a plain-English question with a correct, auditable SQL query and result.
- G2 — Never generate SQL from an ambiguous question.
- G3 — Onboard a new company's database without writing engine code.
- G4 — Keep LLM spend and rate limits under control automatically.
- G5 — Convert trials to paid subscriptions without manual intervention.

**Non-goals (explicitly out of scope for v1)**
- Write access of any kind. Read-only, SELECT-only, forever.
- Data warehousing / ETL / ingestion into our own store. We query *their* DB live.
- Self-hosted or on-prem deployment.
- Mobile apps. Responsive web only.
- Fine-grained row-level security per user (v1 has org-level isolation; per-user RLS is v2).

### 1.5 Success metrics

| Metric | Definition | Target |
| :--- | :--- | :--- |
| Clarification rate | % of questions requiring ≥1 clarification | 20–40% (too low = guessing; too high = annoying) |
| Clarification resolution rate | % of clarifications answered (not abandoned) | > 80% |
| Query success rate | % of READY questions returning rows without error | > 90% |
| Block rate | % of generated SQL rejected by the validator | < 2% (higher = prompt problem) |
| Time-to-first-insight | Registration → first successful query | < 30 min |
| Trial → paid conversion | Orgs converting within 45 days | > 15% |
| Repeat usage | Orgs with ≥10 queries in week 2 | > 50% |

---

## 2. Glossary

| Term | Meaning |
| :--- | :--- |
| **Knowledge pack** | Per-tenant data: `schema.json`, `metrics.json`, `ambiguityRules.json`, `ragMarkdown`. The only place company-specific knowledge lives. |
| **IntentSpec** | Structured representation of what the user wants: intent, entity, metric, filters, time range, limit. |
| **Stock measure** | A quantity at a point in time ("total revenue", "how many customers"). No time window required. |
| **Flow measure** | A quantity over a period ("customers gained", "revenue last month"). Requires a time window. |
| **Completeness gate** | Deterministic check that decides whether an IntentSpec has all required parameters. Owns the READY decision. |
| **Clarification parameter** | A named, typed slot being asked for (`ranking_metric`, `time_range`). Answers are structured, not free text. |
| **Identity key** | Hash of `registrationType + registrationNumber`. The anti-trial-farming anchor. |
| **Control plane** | Our MongoDB — orgs, users, trials, subscriptions, knowledge packs, audit. Never customer data. |

---

## 3. Roles & permissions

| Role | Can do |
| :--- | :--- |
| `owner` | Everything admin can, plus billing, plan changes, delete org |
| `admin` | Manage users, DB connection, knowledge pack (re-upload DDL), theme |
| `member` | Ask questions, see own + shared conversations |

v1 has no per-question data restrictions — every member of an org can query anything the org's read-only DB user can see.

---

## 4. System context

```
┌─────────────────────────────────────────────────────────────────┐
│  React + Vite (apps/web)                                        │
│  theme applied via CSS custom properties from org.theme          │
└───────────────────────────┬─────────────────────────────────────┘
                            │ HTTPS / JSON  (JWT)
┌───────────────────────────▼─────────────────────────────────────┐
│  Express API (apps/api)                                         │
│  auth · orgs · connections · schema/RAG · chat · billing         │
│  trial gate · plan limits · audit                               │
└──────────┬──────────────────────────────────┬───────────────────┘
           │                                  │
┌──────────▼──────────────┐   ┌───────────────▼──────────────────┐
│  MongoDB (control plane)│   │  @datachat/engine                 │
│  orgs, users, trials,   │   │  intent → gate → SQL → validate   │
│  subscriptions, RAG,    │   │  LLM key pool (rotation)          │
│  conversations, audit   │   └───────────────┬───────────────────┘
└─────────────────────────┘                   │ read-only user
                                  ┌───────────▼───────────────────┐
                                  │  Customer DB (MySQL/Postgres) │
                                  │  SELECT only, timeout, capped │
                                  └───────────────────────────────┘
```

**The rule the whole product hangs on:** the engine package contains zero company-specific identifiers. Grep it for a tenant's table names and get nothing.

---

## 5. Functional requirements

Priority: **P0** = required for launch, **P1** = shortly after, **P2** = later.

---

### FR-ORG — Organisation identity & onboarding

| ID | Priority | Requirement |
| :--- | :--- | :--- |
| FR-ORG-1 | P0 | Registration collects: legal name, business identifier + identifier **type**, admin name, business email, phone, org type, website URL. |
| FR-ORG-2 | P0 | Identifier type is chosen from `udyam` (MSME/Udyam), `gstin`, `cin`, `pan`, `other`. The system must **not** assume every org has an MSME number. |
| FR-ORG-3 | P0 | Identifier is validated against a per-type regex at submission, with a type-specific error message. |
| FR-ORG-4 | P0 | A stable `identityKey = sha256(type + normalised number)` is stored and uniquely indexed. |
| FR-ORG-5 | P0 | The same business identifier cannot be registered twice. |
| FR-ORG-6 | P1 | Verification: for MVP, self-declared with `verified: false` and a manual review queue. Real registry verification (Udyam/GST) is behind a pluggable `verificationProvider` interface. |
| FR-ORG-7 | P0 | Org status lifecycle: `pending → trial → active → past_due → suspended / cancelled`. |

**Acceptance criteria**
- [ ] Registering `UDYAM-KA-03-0123456` twice returns a clear conflict error naming the identifier.
- [ ] A malformed GSTIN is rejected client- and server-side before any DB write.
- [ ] Whitespace and case variants of the same identifier collapse to the same `identityKey`.

---

### FR-AUTH — Authentication & access

| ID | Priority | Requirement |
| :--- | :--- | :--- |
| FR-AUTH-1 | P0 | Email + password auth scoped per org. JWT in `httpOnly`, `SameSite`, `Secure` cookie. |
| FR-AUTH-2 | P0 | Passwords hashed with bcrypt (cost ≥ 10). Never logged, never returned. |
| FR-AUTH-3 | P0 | Email is unique **per org**, not globally. |
| FR-AUTH-4 | P0 | Every request resolves to `(orgId, userId, role)`; every query is scoped by `orgId`. |
| FR-AUTH-5 | P1 | Password reset via emailed single-use token (15 min expiry). |
| FR-AUTH-6 | P1 | Invite members by email to join an org with a chosen role. |

**Acceptance criteria**
- [ ] A JWT for org A used against org B's resources is rejected; `orgId` is taken from the token, never from the request body.
- [ ] No endpoint returns a password hash under any projection.

---

### FR-DB — Database onboarding

| ID | Priority | Requirement |
| :--- | :--- | :--- |
| FR-DB-1 | P0 | Admin supplies host, port, database name, dialect (MySQL / PostgreSQL), username, password. |
| FR-DB-2 | P0 | Credentials encrypted at rest with AES-256-GCM; key from env; decrypted only in memory at query time. |
| FR-DB-3 | P0 | Connection is tested before saving: connect, run `SELECT 1`, and probe grants. |
| FR-DB-4 | P0 | The product **requires a read-only user**. If the supplied user holds write privileges, onboarding is blocked with instructions to create `datachat_readonly` (GRANT SELECT only). |
| FR-DB-5 | P0 | Onboarding UI shows the exact SQL to run to create the read-only user, copy-pasteable. |
| FR-DB-6 | P1 | Support SSL/TLS connections. |
| FR-DB-7 | P1 | Re-test connection on demand; surface last error and last-tested timestamp. |

**Acceptance criteria**
- [ ] Saving a connection with a write-capable user fails with `read_only_required` and no credential is persisted.
- [ ] `passwordCipher` never appears in any API response (schema-level `select: false`).
- [ ] A wrong password produces a human-readable error, not a stack trace.

---

### FR-RAG — Schema ingestion → RAG context

*This is the feature that makes the product generic.*

| ID | Priority | Requirement |
| :--- | :--- | :--- |
| FR-RAG-1 | P0 | Org provides schema as DDL paste or file upload (`.sql`). |
| FR-RAG-2 | P0 | DDL is parsed into `schema.json`: tables, columns, types, PKs, FKs, relationships. |
| FR-RAG-3 | P0 | From the schema, the system generates a knowledge pack: prose `ragMarkdown`, `metrics.json`, `ambiguityRules.json` — using the generic meta-prompt (ported from `legacy-python/generic_prompt.md`). |
| FR-RAG-4 | P0 | Generated pack is **reviewable and editable** before activation. |
| FR-RAG-5 | P0 | Knowledge packs are **versioned**. Re-uploading DDL creates v(n+1); it does not overwrite. |
| FR-RAG-6 | P0 | Admin can activate any version and roll back. Conversations record which version answered them. |
| FR-RAG-7 | P1 | Schema **diff** between versions: added/removed tables and columns, shown before activating. |
| FR-RAG-8 | P1 | Introspection path: connect first, read the live schema, skip manual DDL. |
| FR-RAG-9 | P1 | Identical upload (same `sourceHash`) is a no-op, not a new version. |
| FR-RAG-10 | P1 | Mark a column/table as sensitive → excluded from RAG and from generated SQL. |

**Acceptance criteria**
- [ ] Uploading the Olist DDL produces a pack whose `schema.json` lists exactly 4 tables with matching columns and FKs.
- [ ] Uploading a modified DDL creates v2; v1 remains selectable and re-activatable.
- [ ] A question answered under v1 displays which version produced it.
- [ ] Generation failure (bad DDL, model error) leaves the previous active version serving. It never leaves the org with no active pack.
- [ ] Engine code contains no Olist identifiers; a second unrelated schema works with zero code changes.

---

### FR-ENG — Query engine

| ID | Priority | Requirement |
| :--- | :--- | :--- |
| FR-ENG-1 | P0 | **Intent Analyzer** (LLM call A) converts a question into an `IntentSpec`. It must have no code path or output schema that can produce SQL. |
| FR-ENG-2 | P0 | **Completeness gate** (deterministic, no LLM) decides READY. The model's self-reported readiness is advisory only and logged. |
| FR-ENG-3 | P0 | Required slots by intent; `time_range` required iff `measure_type == flow`. |
| FR-ENG-4 | P0 | If a flow measure has no window **and** the pack defines `default_time_window`, auto-apply it and disclose the range used. |
| FR-ENG-5 | P0 | Clarification questions and their options come from the knowledge-pack registry, not free model output. |
| FR-ENG-6 | P0 | Clarification answers are structured `{parameter, value}`, not parsed from English strings. |
| FR-ENG-7 | P0 | Max 2 clarification rounds per question, then escalate to a free-text prompt. |
| FR-ENG-8 | P0 | **SQL Generator** (LLM call B) raises `GateViolation` if state is not READY. |
| FR-ENG-9 | P0 | **SQL Validator** parses to an AST (`node-sql-parser`) and enforces: single statement, SELECT/CTE/UNION-of-selects only, no INTO OUTFILE, no system schemas, table + column allow-lists, no stacked statements, LIMIT injected/clamped, join-count cap, no sleep/DoS functions. |
| FR-ENG-10 | P0 | Execution: session statement timeout, hard row cap, read-only user. |
| FR-ENG-11 | P0 | Results rendered as a table, with automatic chart suggestion and CSV download. |
| FR-ENG-12 | P0 | Conversation state is serialisable and persisted, so a conversation survives restarts. |
| FR-ENG-13 | P1 | Query history per org with the SQL, intent and outcome for every question. |
| FR-ENG-14 | P2 | Follow-up questions resolved against prior context ("and by state?"). |

**Acceptance criteria (the golden set)**
- [ ] "Who is our best customer?" → asks how to define "best" with ≥3 options.
- [ ] "How many customers did we gain?" → asks for a date range.
- [ ] "Show me the top 10 customers by total spending in 2025." → **READY immediately**, zero clarifications.
- [ ] "What is our total revenue?" → READY (stock measure).
- [ ] Unknown metric ("total profit") → clarification or explicit unsupported-metric error; never an invented expression.
- [ ] Question referencing a table not in the pack → blocked by the allow-list, not a hallucinated join.
- [ ] Forcing the model to report `ready` with `metric: null` → engine still asks (proves the app owns the gate).
- [ ] Validator accepts `SELECT updated_at FROM t` and `WHERE note = 'DROP TABLE x'`.
- [ ] Validator rejects `DROP`, stacked statements, `INTO OUTFILE`, `information_schema`, `SLEEP()` — each with a distinct reason.

---

### FR-KEY — LLM API key rotation

*Directly addresses token-limit-exceeded and rate-limit failures.*

| ID | Priority | Requirement |
| :--- | :--- | :--- |
| FR-KEY-1 | P0 | Support N provider keys, configured as `GROQ_API_KEYS` (comma-separated) and/or `GROQ_API_KEY_n`. |
| FR-KEY-2 | P0 | Requests are spread across keys (least-recently-used) so no single key absorbs all traffic. |
| FR-KEY-3 | P0 | Per-key token and request budgets tracked over a rolling window (`GROQ_TPM_PER_KEY`, `GROQ_RPM_PER_KEY`). A key at budget is skipped in favour of one with headroom. |
| FR-KEY-4 | P0 | On **429 / rate limit**, the key is cooled down using the provider's `Retry-After` (parsed from headers or message) and the request is retried immediately on the next available key. |
| FR-KEY-5 | P0 | On **token/quota exhaustion** (413, token-limit errors), the key cools for the remainder of the window. |
| FR-KEY-6 | P0 | On **401/403**, the key is retired permanently and excluded from rotation. |
| FR-KEY-7 | P0 | On transient errors (5xx, network), exponential backoff with jitter; key retired after N consecutive failures. |
| FR-KEY-8 | P0 | If every key is unavailable, return a typed `RateLimitError` carrying the earliest `retryAfterMs` so the API can respond `429` with `Retry-After` and the UI can show "try again in Ns". |
| FR-KEY-9 | P1 | Per-key stats (requests, tokens, cooldowns, failures) exposed on an operator endpoint. |
| FR-KEY-10 | P1 | Emit rotation events (`retire`, `cooldown`, `exhausted`) for alerting. |
| FR-KEY-11 | P2 | Per-org token budgets / fair-share scheduling. |

**Acceptance criteria**
- [ ] With 3 keys where key 1 is rate-limited, a request still succeeds on key 2 without user-visible error.
- [ ] A dead (401) key is never retried for the process lifetime.
- [ ] When all keys are cooling, the API returns 429 with an accurate `Retry-After` rather than hanging.
- [ ] Keys are never logged; only opaque key IDs (`key-1`, `key-2`) appear in logs and audit.

---

### FR-THEME — White-label theming

| ID | Priority | Requirement |
| :--- | :--- | :--- |
| FR-THEME-1 | P0 | Org supplies a website URL during onboarding. |
| FR-THEME-2 | P0 | Server fetches the page and derives a proposed theme: primary/accent colours, logo (og:image), font. |
| FR-THEME-3 | P0 | Proposed theme is **reviewed and editable** before saving — never applied blind. |
| FR-THEME-4 | P0 | Manual fallback: pick colours, upload logo, set radius/font. Available whenever extraction fails. |
| FR-THEME-5 | P0 | Theme is applied via CSS custom properties scoped to the org session, so switching orgs switches the entire UI. |
| FR-THEME-6 | P0 | Malicious or non-http(s) URLs (e.g. `javascript:`) are rejected at normalisation. |
| FR-THEME-7 | P0 | Extraction has a timeout (8s) and fails soft — onboarding continues with the manual picker. |
| FR-THEME-8 | P1 | Dark mode variant derived from the brand palette. |
| FR-THEME-9 | P2 | Re-sync theme from website on demand. |

**Acceptance criteria**
- [ ] A site with `theme-color: #ff6b00` and `--brand-primary: #ff6b00` yields `#ff6b00` as primary.
- [ ] Near-greys and near-blacks/whites are excluded from brand-colour candidates.
- [ ] A site that blocks the fetch (403/timeout/non-HTML) surfaces "couldn't read your site — set colours manually" and does not block onboarding.
- [ ] The org logo URL is absolutised against the site root.

---

### FR-TRIAL — Free trial

| ID | Priority | Requirement |
| :--- | :--- | :--- |
| FR-TRIAL-1 | P0 | 30-day free trial starts at org registration (`TRIAL_DAYS` configurable). |
| FR-TRIAL-2 | P0 | Trial eligibility is bound to the **business identity**, not the email — one trial per `identityKey`. |
| FR-TRIAL-3 | P0 | Dashboard shows days remaining; warnings at 7, 3 and 1 day. |
| FR-TRIAL-4 | P0 | Trial status: `trialing → active` (converted) / `expired` / `cancelled`. |
| FR-TRIAL-5 | P0 | Trial plan has real limits (queries/month, rows/query, seats, RAG versions) enforced server-side. |
| FR-TRIAL-6 | P0 | On expiry the org moves to `suspended` and query access is cut. Data and config are retained. |
| FR-TRIAL-7 | P1 | Conversion at any point during the trial keeps remaining days or switches immediately (configurable). |
| FR-TRIAL-8 | P1 | Post-expiry grace window (e.g. 7 days) where data is retained before deletion. |

**Acceptance criteria**
- [ ] Registering with the same business identifier under a new email is refused a second trial.
- [ ] An expired trial org receives `402`/`403` on chat endpoints with a paywall response, not a generic error.
- [ ] Query limits are enforced before the engine is called; the LLM is never billed for a request that would be rejected.

---

### FR-BILL — Billing & payment portal

| ID | Priority | Requirement |
| :--- | :--- | :--- |
| FR-BILL-1 | P0 | Plans: Starter, Growth, Enterprise (see pricing table). |
| FR-BILL-2 | P0 | Razorpay as payment provider (UPI, cards, netbanking) — Indian MSME market. Provider abstraction so Stripe can be added. |
| FR-BILL-3 | P0 | Monthly subscription checkout from the billing page. |
| FR-BILL-4 | P0 | We store provider identifiers and status **only**. No card data touches our systems (PCI scope minimisation). |
| FR-BILL-5 | P0 | Webhook endpoint verifies provider signature and processes: `payment.captured`, `payment.failed`, `subscription.charged`, `subscription.cancelled`. |
| FR-BILL-6 | P0 | Webhooks are idempotent — replayed events do not double-apply. |
| FR-BILL-7 | P0 | Invoice history with provider-hosted invoice links. |
| FR-BILL-8 | P0 | Cancel subscription (at period end) from the portal. |
| FR-BILL-9 | P1 | Plan upgrade/downgrade with proration handled by the provider. |
| FR-BILL-10 | P1 | GST-compliant invoices with org legal name, address and GSTIN where applicable. |
| FR-BILL-11 | P2 | Annual plans with discount. |

**Pricing (indicative, INR/month)**

| Plan | Price | Queries/mo | Rows/query | Seats | RAG versions |
| :--- | ---: | ---: | ---: | ---: | ---: |
| Trial | ₹0 | 200 | 1,000 | 3 | 3 |
| Starter | ₹2,999 | 2,000 | 5,000 | 10 | 10 |
| Growth | ₹9,999 | 20,000 | 20,000 | 50 | 50 |
| Enterprise | Custom | Custom | Custom | Custom | Custom |

**Acceptance criteria**
- [ ] A tampered webhook signature is rejected with 400 and never mutates subscription state.
- [ ] Replaying the same `payment.captured` event twice results in one payment record and one period extension.
- [ ] Successful payment transitions org `suspended → active` and restores query access without redeploy.
- [ ] No endpoint or log ever contains a card number, CVV or full provider secret.

---

### FR-CUT — Service suspension

| ID | Priority | Requirement |
| :--- | :--- | :--- |
| FR-CUT-1 | P0 | Non-serviceable statuses (`suspended`, `cancelled`, `pending`) block all query endpoints. |
| FR-CUT-2 | P0 | Blocked access returns a structured paywall response (reason, days expired, upgrade URL) — the UI shows a paywall, not a broken chat. |
| FR-CUT-3 | P0 | Payment failure enters `past_due` with a 3-day grace period during which service continues. |
| FR-CUT-4 | P0 | After grace, org → `suspended`; admin can still log in, view data and billing, and recover by paying. |
| FR-CUT-5 | P0 | Suspension is reversible: payment restores service with configuration and history intact. |
| FR-CUT-6 | P1 | Scheduled job sweeps expired trials and past-due subscriptions daily. |

**Acceptance criteria**
- [ ] Suspended org: chat blocked, login works, billing accessible, knowledge pack viewable read-only.
- [ ] `past_due` org: service continues, persistent banner warns of days remaining.
- [ ] Paying from a suspended state restores access within one webhook round-trip.

---

### FR-AUD — Audit & observability

| ID | Priority | Requirement |
| :--- | :--- | :--- |
| FR-AUD-1 | P0 | Every generated query is logged **before** execution — allowed or blocked — with question, SQL, reason, row count, duration, org, user. |
| FR-AUD-2 | P0 | Result rows are never logged. |
| FR-AUD-3 | P0 | Auth events, connection changes, RAG version activations and billing events are audited. |
| FR-AUD-4 | P0 | Audit log is append-only from the application's perspective. |
| FR-AUD-5 | P1 | Operator dashboard: clarification rate, block rate, p50/p95 latency, key-pool health. |
| FR-AUD-6 | P1 | Alert on: all keys exhausted, block-rate spike, provider error spike. |

---

## 6. Non-functional requirements

| Area | Requirement |
| :--- | :--- |
| **Security — SQL** | SELECT-only enforced at three layers: validator AST, session timeout, read-only DB grant. |
| **Security — credentials** | Customer DB passwords AES-256-GCM at rest; LLM keys from env only; no secrets in logs. |
| **Security — tenancy** | Every query scoped by `orgId` from the JWT. Cross-tenant read is a P0 incident. |
| **Security — transport** | TLS everywhere; JWT in httpOnly Secure SameSite cookies; Helmet; CORS restricted to the web origin. |
| **Performance** | p50 < 4s and p95 < 10s for a READY question; clarification response < 2s. |
| **Reliability** | LLM failure degrades to a clear error, never a wrong answer. Key exhaustion → 429 with `Retry-After`. |
| **Cost control** | Small/fast model for intent, large model for SQL. RAG chunking so prompts don't grow without bound. Per-plan query caps. |
| **Scalability** | Stateless API (serialised conversation state in Mongo) so instances scale horizontally. |
| **Compliance** | DPDP-aware: minimal PII, data residency in-region, documented retention, export/delete on request. |
| **Accessibility** | WCAG 2.1 AA on onboarding and chat; keyboard-operable clarification controls. |
| **Internationalisation** | Externalised strings; INR/en-IN default; number and date formatting locale-aware. |

---

## 7. Data model (control plane)

| Collection | Purpose | Key fields |
| :--- | :--- | :--- |
| `organizations` | Tenant | legalName, registrationType/Number, identityKey, verified, websiteUrl, theme, status, plan |
| `users` | People | orgId, email, passwordHash, role |
| `trials` | Trial per org | orgId, identityKey, startedAt, expiresAt, status |
| `subscriptions` | Billing state | orgId, plan, status, provider ids, period |
| `payments` | Transactions | orgId, providerPaymentId, amount, currency, status |
| `database_connections` | Customer DB | orgId, dialect, host, port, database, username, passwordCipher, readOnlyVerified |
| `rag_contexts` | **Versioned** knowledge pack | orgId, version, isActive, source, sourceHash, schemaJson, metricsJson, ambiguityRulesJson, ragMarkdown |
| `conversations` | Threads | orgId, userId, state, ragContextVersion |
| `queries` | Query history + analytics | orgId, question, outcome, intent, generatedSql, rowCount, durationMs, llmKeyId |
| `audit_logs` | Append-only trail | orgId, userId, action, entity, meta, ip |

---

## 8. API surface (initial)

| Method | Path | Purpose |
| :--- | :--- | :--- |
| GET | `/api/health` | Liveness + Mongo + key-pool status |
| POST | `/api/auth/register` | Create org + owner + start trial |
| POST | `/api/auth/login` · `/logout` · GET `/me` | Session |
| GET/PATCH | `/api/orgs/:id` | Org profile, theme, registration |
| POST | `/api/orgs/:id/theme/import` | Derive theme from website URL |
| GET/POST | `/api/orgs/:id/members` | Member management |
| POST | `/api/connections` · `/:id/test` | DB onboarding, connection test |
| POST | `/api/schema/upload` | DDL → new RAG version |
| GET | `/api/schema/versions` · POST `/:id/activate` | Version list, activate/rollback |
| GET | `/api/schema/diff/:from/:to` | Schema diff between versions |
| POST | `/api/chat` · POST `/api/chat/answer` | Ask; answer a clarification |
| GET | `/api/chat/conversations` · `/:id` | History |
| GET | `/api/billing/plans` · `/status` | Plans, current standing |
| POST | `/api/billing/subscribe` · `/cancel` | Subscription lifecycle |
| POST | `/api/billing/webhook` | Provider webhook (signature-verified) |
| GET | `/api/audit` | Org audit trail |

All routes except health and auth require a valid JWT and resolve `orgId` from the token.

---

## 9. Screens

| # | Screen | Core requirements |
| :--- | :--- | :--- |
| 1 | Landing | Value prop, pricing, sign-up CTA |
| 2 | Register | Org details, identifier type + number, website URL, admin account |
| 3 | Theme review | Proposed brand from website, editable, manual fallback |
| 4 | DB onboarding | Connection form, read-only user SQL helper, test connection |
| 5 | Schema upload | Paste/upload DDL, review generated knowledge pack, activate |
| 6 | Dashboard | Trial countdown, usage vs limits, recent questions |
| 7 | Chat | Question input, clarification UI (date range picker / option buttons), result table, chart, SQL disclosure, CSV |
| 8 | Query history | Past questions with SQL, outcome, version used |
| 9 | Billing | Plan comparison, subscribe, invoices, cancel |
| 10 | Paywall | Shown when trial expired / suspended; upgrade path |
| 11 | Settings | Org profile, theme, members, connections, RAG versions |

Clarification UI is a first-class surface, not an afterthought: structured controls (date pickers, option buttons) rather than free-text rephrasing.

---

## 10. Edge cases & failure modes

| Scenario | Required behaviour |
| :--- | :--- |
| Question is ambiguous | Ask one structured question; never guess. |
| User answers with something off-script | Treated as a new question; state resets cleanly. |
| Question needs >2 clarifications | Escalate with a free-text prompt after round 2. |
| Generated SQL references an unknown table/column | Blocked by validator; logged; user sees a safe error. |
| Query returns 0 rows | Report "no results" with the SQL shown, rather than implying failure. |
| Query exceeds timeout | Kill at session timeout; return a clear timeout message; log it. |
| Result exceeds row cap | Truncate and disclose the cap. |
| LLM returns malformed JSON | Retry once with a corrective nudge; then fail cleanly. |
| All API keys rate-limited | 429 with `Retry-After`; UI shows "try again in Ns". |
| Customer DB unreachable | Connection error surfaced; nothing partially executed. |
| Schema changed but DDL not re-uploaded | Queries may fail; prompt a re-upload when a table-not-found error recurs. |
| Trial expires mid-conversation | In-flight request completes; next request returns the paywall. |
| Payment webhook arrives twice | Idempotent — one application. |
| Org deleted | Conversations, connections and RAG versions purged; audit retained per policy. |

---

## 11. Analytics & instrumentation

| Event | Why it matters |
| :--- | :--- |
| `question_asked` | Volume, active orgs |
| `clarification_requested` / `_answered` / `_abandoned` | Gate tuning — the core product metric |
| `model_disagreed_with_gate` | Prompt/gate divergence; feeds prompt iteration |
| `sql_blocked` (with reason) | Validator and prompt quality |
| `query_executed` (duration, rows) | Performance |
| `key_rotated` / `key_retired` / `all_keys_exhausted` | Spend and reliability |
| `rag_version_activated` | Adoption of schema-change workflow |
| `trial_expired` / `converted` | Conversion funnel |

---

## 12. Release plan

| Milestone | Scope | Exit criteria |
| :--- | :--- | :--- |
| **M0 — Engine** | Key rotation, intent analyzer, completeness gate, SQL generator, validator, executor, golden-set tests | All 15 golden cases pass with a mocked LLM; no company identifiers in engine code |
| **M1 — Auth & orgs** | Registration with identifier types, identity key, login, RBAC, trial start | Duplicate business identifier refused a second trial |
| **M2 — DB onboarding** | Connection form, encryption, read-only verification | Write-capable user cannot be saved |
| **M3 — Schema → RAG** | DDL parse, knowledge-pack generation, versioning, activation/rollback | Second unrelated schema works with zero code changes |
| **M4 — Chat UI** | Themed chat, clarification controls, results, charts, history | End-to-end: register → connect → upload DDL → ask → answer |
| **M5 — Billing** | Plans, Razorpay checkout, webhooks, invoices, paywall | Trial expiry cuts service; payment restores it |
| **M6 — Hardening** | Rate limiting, monitoring, alerts, backup/restore, load test | p95 within budget; alerting verified |

---

## 13. Assumptions & open decisions

Defaults applied where a decision was pending — please confirm or override:

| # | Assumption | Why | Needs your call? |
| :--- | :--- | :--- | :--- |
| A1 | **JavaScript (ESM)**, not TypeScript | Chosen earlier for the engine; kept consistent across packages | Yes — TS would catch contract errors between engine and API |
| A2 | **Groq** as LLM provider | Existing usage; `llama-3.1-8b-instant` for intent, `llama-3.3-70b-versatile` for SQL | Confirm models/pricing still fit |
| A3 | **MySQL first**, PostgreSQL via dialect adapter | Matches the existing Olist DB | Postgres-only would simplify |
| A4 | **Razorpay** | Indian MSME/Udyam target; UPI is table-stakes there | Stripe if selling abroad |
| A5 | **Self-declared verification** for MVP | Real Udyam/GST registry APIs need onboarding and legal review | Manual review queue vs auto-verify |
| A6 | **Advisory theme extraction** with manual fallback | Scraping is unreliable; blocking signup on it would be fatal | Auto-apply without review is an alternative |
| A7 | **Org-level isolation only** in v1 | Per-user row-level security is a v2 concern | Some prospects may require RLS to buy |
| A8 | **30-day trial**, identity-bound, no card required | Lower friction, abuse controlled by identity key | Card-upfront is the alternative |
| A9 | **Live query**, no data replication | Simpler trust story; no data leaves the customer | Caching/materialisation may be needed for large DBs |
| A10 | **Pricing** in the table above is a placeholder | Needs validation against the market | Yes |

---

## 14. Traceability

| Requirement group | Origin |
| :--- | :--- |
| FR-ENG-1…14 | Project summary §2, §10–11, §21 Ph2–3, §23, §26 |
| FR-KEY-1…11 | New requirement — token limit exceeded / rate limits |
| FR-ORG-1…7 | Project summary §14–15 (registration, trial abuse) |
| FR-RAG-1…10 | Project summary §7, §18, §21 Ph4 |
| FR-DB-1…7 | Project summary §17 |
| FR-TRIAL / FR-BILL / FR-CUT | Project summary §15–16, §21 Ph7 |
| FR-AUD-1…6 | Project summary §21 Ph3, Ph8 |
| Non-functional / control plane | Project summary §19–20 |
