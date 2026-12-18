# API reference

The FastAPI backend serves interactive documentation at **http://localhost:8001/docs** (Swagger) and **/redoc**. A copy of the OpenAPI schema is in `docs/openapi.json`. To regenerate it:

```cmd
python -c "import json; from losshunter.api import app; json.dump(app.openapi(), open('docs/openapi.json', 'w'), indent=2)"
```

The browser never calls the API directly: every page calls a Nuxt server route in `web/server/api/`, which keeps the session token in an httpOnly cookie and forwards the request with `Authorization: Bearer <token>`.

## Authentication

| Method | Path | Who | Notes |
|---|---|---|---|
| POST | `/api/auth/signup` | anyone | `{email, full_name, password}`. Creates a supervisor and emails a verification link. Disposable and invalid emails are rejected. The same reply is given whether or not the email already exists |
| POST | `/api/auth/verify` | anyone | `{token}` from the email link; single use, expires after 24 h |
| POST | `/api/auth/resend` | anyone | `{email}` |
| POST | `/api/auth/login` | anyone | `{email, password}` returns `{access_token, user}`. Locked for 15 min after 5 failures |
| GET | `/api/auth/me` | logged in | |
| POST | `/api/auth/logout` | logged in | Recorded in the audit log |

## Dashboard and losses

| Method | Path | Who | Notes |
|---|---|---|---|
| GET | `/api/dashboard/summary?start&end` | all roles | Totals, OEE, daily trend, per-line OEE, override rate. Supervisors only see their lines |
| GET | `/api/dashboard/machines?start&end` | all roles | Per-machine OEE, energy, loss and current state |
| GET | `/api/dashboard/live` | all roles | Latest reading time and the latest day's losses |
| GET | `/api/dashboard/shifts` | all roles | Shift codes and times from factory.yaml |
| GET | `/api/losses` | all roles | Filters: `start, end, line, machine, loss_type, status (open, approved, corrected, dismissed, waiting_decision, waiting_fix, resolved), severity, analysed, sort (rm, date, date_asc), page, page_size` |
| GET | `/api/losses/{id}` | all roles | Loss, evidence records, quarantined notes, notes waiting for review, cause history, alert, corrections |
| POST | `/api/losses/{id}/decision` | supervisor, manager | `{action: approve, dismiss or wrong_cause, correct_cause, reason}`. Only supervisors can submit `wrong_cause` |
| POST | `/api/losses/{id}/resolve` | supervisor, manager | `{note}` (3 to 500 characters). Only after Approve or Wrong cause; records who fixed it and when |
| POST | `/api/losses/{id}/analyse` | all roles | Runs the cause finder now |
| GET | `/api/notes?status&line&start&end&page` | all roles | Shift notes on the user's lines. `status`: `pending` (default), `approved`, `rejected` or `all` |
| POST | `/api/notes/{id}/review` | supervisor, manager | `{action: approve or reject, reason}`. The AI reads a note only after approval; rejecting needs a reason; notes held by the safety screen can only be rejected |
| GET | `/api/losses/causes` | all roles | Allowed causes, actions and alarm codes |

## Reports and chat

| Method | Path | Who | Notes |
|---|---|---|---|
| GET | `/api/reports` | all roles | |
| GET | `/api/reports/{id}` | all roles | Full content and text |
| POST | `/api/reports/build` | manager, admin | `{kind: monthly or weekly, period: "2026-11" or "2026-11-23"}` |
| POST | `/api/reports/{id}/send` | manager, admin | Email and Telegram |
| POST | `/api/chat` | all roles | `{message, history}` returns `{status, reply, citations}`. `status` is `answered`, `refused_injection`, `refused_access`, `refused_unverified` or `ai_unavailable` |

## Data ingestion

| Method | Path | Who | Notes |
|---|---|---|---|
| POST | `/api/ingest/{kind}` | `X-API-Key`, manager, admin | JSON list of rows; `kind` is `events`, `counts`, `meter`, `notes` or `bills` |
| POST | `/api/ingest/upload/{kind}` | `X-API-Key`, manager, admin | Multipart `file`: `.csv` or `.xlsx`, up to 10 MB |
| POST | `/api/ingest/bill` | `X-API-Key`, manager, admin | Multipart `file`: `.png`, `.jpg` or `.txt`. OCR, safety screen, extraction, grounding check |
| GET | `/api/ingest/templates/{kind}` | logged in | CSV template |

## Setup

| Method | Path | Who | Notes |
|---|---|---|---|
| GET | `/api/setup/status` | logged in | `{configured}`: false until factory settings exist |
| GET | `/api/setup/template` | admin | Draft settings for the wizard, with no company, lines or alarm codes |
| GET | `/api/setup/first-run` | public | `{needs_admin, ai_configured}`: `needs_admin` is true only in the installed app before the first account exists |
| POST | `/api/setup/first-admin` | public, setup code | `{setup_code, email, full_name, password, openai_api_key}`: creates the first admin with the code shown in the app window and saves the key to the app's `.env`. `403` for a wrong code, `409` once an account exists |

Until the factory is set up, routes that need it answer `409` with `{detail, setup_required: true}`.

## Administration

| Method | Path | Who | Notes |
|---|---|---|---|
| GET, PUT | `/api/admin/factory` | admin | factory.yaml as JSON; PUT validates everything before saving and also creates the file on first setup. Errors name the line and machine, e.g. `Line L1, machine M1-02, running_kw: ...` |
| GET, POST | `/api/admin/users` | admin | POST creates a verified account |
| PATCH | `/api/admin/users/{id}` | admin | `{role, lines, is_active}` |
| GET | `/api/admin/rules` | manager, admin | Suggested, active, retired and rejected rules with their corrections |
| POST | `/api/admin/rules/{id}/approve`, `/reject`, `/rollback` | admin | Approval can set `action_type` and `suggested_action` |
| GET | `/api/admin/audit?page&action` | admin | |
| GET | `/api/admin/quarantine` | manager, admin | Notes held back by the safety screen |
| POST | `/api/admin/detect` | manager, admin | `{start, end}`; recalculates metrics and losses |
| POST | `/api/admin/analyse` | manager, admin | `{limit}`; runs the cause finder on pending losses |

## Errors

| Status | Meaning |
|---|---|
| 401 | Not logged in, token expired or tampered, or role changed since login |
| 403 | Role not allowed |
| 404 | Not found, or on a line you cannot see (the API does not reveal which) |
| 413 | Upload or request body too large |
| 422 | Validation failed; `detail` lists each field and message |
| 429 | Rate limit; see the `Retry-After` header |
| 500 | Unexpected error; logged on the server, generic message returned |
