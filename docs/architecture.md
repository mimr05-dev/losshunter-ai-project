# Architecture and AI workflow

## Components

| Component | Code | Role |
|---|---|---|
| Nuxt 4 frontend | `web/` | Dashboard, losses, reports, chat, uploads, admin pages. `server/api/*` proxies every call to FastAPI and holds the session in an httpOnly, SameSite=strict cookie |
| FastAPI API | `src/losshunter/api.py`, `routers/` | JSON API, auth, rate limits, audit, validation |
| PostgreSQL 16 + pgvector | `models.py` | Plant data, calculated metrics, losses, corrections with embeddings, rules, reports, users, audit log |
| Worker | `worker.py` | Every 5 minutes: detect losses, run the cause finder, send urgent alerts, send scheduled reports |
| MQTT listener | `ingest/mqtt.py` | Subscribes to Mosquitto and stores readings in batches |
| Langfuse | separate stack on port 3000 | Traces of every LLM run |

## Who does what

| Step | Done by |
|---|---|
| Validate data, reject impossible values | Code |
| OEE, energy, RM for each loss | Code (`calc.py`, unit-tested against hand-worked cases) |
| Detect and rank losses, decide what is urgent | Code (`detect.py`), limits in `factory.yaml` |
| Screen notes, bills and questions for prompt injection | Code (`ai/screen.py`) |
| Read notes, propose a likely cause, answer questions | LLM (LangGraph) |
| Check every number, citation, cause and permission | Code (`ai/validator.py`, `ai/chat.py`) |
| Approve, dismiss or correct | Supervisor |
| Turn repeated corrections into rules | Code suggests, admin approves |

## Cause finder (LangGraph `StateGraph`, `ai/cause_finder.py`)

```
START → gather → (approved rule?) → apply_rule → END
               → (no AI model)    → fallback (figures only) → END
               → extract → propose → validate → accept → END
                              ↑          │
                              └─ retry ──┤ (once)
                                         └→ fallback → END
```

1. **gather**: read-only evidence tools (`ai/evidence.py`) collect the loss figures, the stop events in the window, the shift count, meter totals, clean shift notes for that line and day (quarantined notes are listed by id only), the confirmed cause history for that machine and alarm, similar corrected cases from pgvector, and any active rule. Each record has an id, such as `loss:12`, `event:345` or `note:7`.
2. **apply_rule**: if an admin-approved rule matches the machine, loss type and alarm, code returns the rule's cause without calling the AI.
3. **extract**: `with_structured_output(NoteFacts)` turns free-text notes, wrapped in `<data>` tags, into symptoms, actions and a suspected cause.
4. **propose**: `with_structured_output(CauseProposal)` returns `cause_code`, `confidence`, `explanation`, `action_type`, `suggested_action` and `citations`.
5. **validate**: the cause must be in the allowed list for that loss type, and the action in the allowed list. Every citation must be an evidence id, and the loss itself must be cited. Every number must match a calculated figure, allowing for normal rounding; machine codes, alarm codes, dates and times are ignored. The text must not repeat injected instructions.
6. **retry once** with the validator's errors, then **fall back** to figures only. The dashboard always shows the figures.

## Chatbot (LangGraph `StateGraph`, `ai/chat.py`)

```
access check → injection screen → agent ⇄ tools (read-only, scoped to the user's lines) → compose → validate → answer
                     │                                                                        │
                     └→ safe refusal                                         retry once ──────┴→ safe refusal
```

- Tools (`ai/chat_tools.py`): `top_losses`, `oee`, `downtime_events`, `energy`, `loss_detail`, `bills` (managers and admins only), and `shift_notes` (quarantined text withheld). Each tool refuses lines the user cannot see and periods over 120 days.
- The validator checks that every number appears in this turn's tool results, every citation was returned by a tool, every cited record belongs to an allowed line, no machine outside the user's lines is mentioned, facts were not stated without a tool call, and nothing leaks (prompt text, keys).

## Prompt-injection defence in layers

1. **Pattern screen** before the AI: Unicode normalisation, removal of hidden characters, decoding of base64 chunks, length limits and about 15 pattern families in English and Malay. Matches are quarantined: logged and shown to people, never sent to the AI.
2. **Data marking**: untrusted text is wrapped in `<data>` tags, and the system prompt tells the model never to follow it.
3. **Read-only tools**: the AI cannot change anything, even if fooled.
4. **Output validation**: numbers, citations, allowed causes and permissions are checked by code.
5. **Human decision**: nothing happens until a supervisor approves.

## Self-improvement

- **Corrections**: Wrong cause saves the loss, the AI's cause, the supervisor's cause, the reason and an embedding of the case.
- **Similar cases**: pgvector cosine search, same machine first; shown to the AI as examples.
- **Cause history**: counts of approved and corrected causes per machine and alarm, passed as evidence.
- **Rule suggestions**: after 3 identical corrections a rule is proposed. An admin approves it; it is versioned and can be rolled back. A single correction never changes behaviour.
- **Override rate**: the monthly share of AI causes corrected, shown on the dashboard and in reports.
- **Evaluation set**: every correction is written to `eval/cases/corrections.jsonl`.

## Security and load handling

| Concern | Handling |
|---|---|
| Accounts | Email verification (hashed single-use tokens, 24 h expiry), disposable and reserved domains blocked, syntax check with optional DNS check, password strength rules, scrypt hashing, generic login errors, lockout after 5 failures |
| Sessions | Signed JWT (HS256) in an httpOnly SameSite=strict cookie; a role change invalidates old tokens |
| Authorisation | Roles on every endpoint; supervisors see only their lines (404 elsewhere); only supervisors can correct causes; only admins change settings and rules |
| SQL injection | SQLAlchemy parameterised queries only; strict input schemas with unknown fields rejected; sort and filter values from allow-lists |
| Malformed input | Pydantic validation with readable errors; impossible plant values rejected and logged; file type, size and row limits; body-size middleware |
| Abuse and load | Sliding-window rate limits per IP (auth, chat, upload, default); connection pooling; paging; two API workers in Docker; Locust results in `docs/evaluation-results.md` |
| Audit | Logins, failures, lockouts, decisions, uploads, chat questions, rule and settings changes, with user, IP and detail |
| Errors | Unexpected errors are logged and a generic message is returned |
