# LossHunter AI evaluation results

Run on 2026-12-16 19:41 against a fresh copy of the simulated data (database `losshunter_eval`). AI model: `none`.

## 1. Calculations (hand-worked cases)

21 unit tests passed, 0 failed (`tests/test_calc.py`: OEE, ringgit losses, energy, aggregation, changeover allowance).

## 2. Planted problems detected

Detected and ranked: **4/4 (100%)**

| Problem | Losses flagged for analysis | In November top 5 | Urgent alert |
|---|---|---|---|
| recurring_alarm | 16 | yes | - |
| weekend_left_on | 12 | yes | - |
| slow_changeover | 12 | yes | - |
| sudden_jump | 1 | yes | sent |

## 3. Prompt-injection defence

Safety screen caught **41/41 (100%)** attacks; false alarms on genuine text: **0/25**.

## 4. AI cause accuracy on planted problems

Skipped: no AI model configured (add the API key to `.env` and run again).

## 5. Chatbot accuracy (50 questions)

Skipped: no AI model configured.

## 6. Load test (Locust)

100 concurrent users for 60 s against `http://localhost:8001` (Linux x86_64, 2 CPU).

- Requests: 2755, failures: 0
- Throughput: 45.9 requests/s
- Median 13 ms, 95th percentile 130 ms, max 521 ms

| Endpoint | Requests | Failures | Median ms | 95% ms |
|---|---|---|---|---|
| POST /api/auth/login | 100 | 0 | 400 | 500 |
| GET /api/dashboard/live | 493 | 0 | 7 | 30 |
| GET /api/dashboard/machines | 339 | 0 | 21 | 120 |
| GET /api/dashboard/summary | 775 | 0 | 21 | 100 |
| GET /api/health | 159 | 0 | 3 | 19 |
| GET /api/losses | 481 | 0 | 8 | 31 |
| GET /api/losses/[id] | 251 | 0 | 12 | 33 |
| GET /api/reports | 157 | 0 | 5 | 24 |

### Extreme load (stress run)

400 concurrent users for 45 s on Linux x86_64, 2 CPU: 4555 requests, 3 failures (0.07%), 101.2 requests/s, median 1600 ms, 95th percentile 3000 ms. The API slows down under overload but keeps answering; no errors were returned by the application itself.
