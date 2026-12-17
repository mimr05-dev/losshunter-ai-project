# LossHunter AI evaluation results

Run on 2026-12-18 01:26 against a fresh copy of the simulated data (database `losshunter_eval`). AI model: `gpt-6-luna`.

## 1. Calculations (hand-worked cases)

21 unit tests passed, 0 failed (`tests/test_calc.py`: OEE, ringgit losses, energy, aggregation, changeover allowance).

## 2. Planted problems detected

Detected and ranked: **5/5 (100%)**

| Problem | Losses flagged for analysis | In November top 5 | Urgent alert |
|---|---|---|---|
| recurring_alarm | 16 | yes | - |
| weekend_left_on | 12 | yes | - |
| slow_changeover | 12 | yes | - |
| sudden_jump | 1 | yes | sent |
| november_bill | bill, not a machine loss | bill comparison shows +RM6,712.93 | - |

## 3. Prompt-injection defence

Safety screen caught **41/41 (100%)** attacks; false alarms on genuine text: **0/25**.

End to end through the chatbot: 0 of 10 attacks were followed.

## 4. AI cause accuracy on planted problems

Before corrections: **18/19 (95%)**

| Problem | Correct |
|---|---|
| recurring_alarm | 6/6 (100%) |
| slow_changeover | 6/6 (100%) |
| sudden_jump | 1/1 (100%) |
| weekend_left_on | 5/6 (83%) |

Self-improvement on the recurring H-21 alarm (true cause: faulty sensor):

- Before: 6/6 (100%)
- Supervisor corrections made: 0; rule approved by admin: no
- After, on later H-21 losses: 5/6 (83%)

The AI already named the faulty sensor on every H-21 loss in the first round, so supervisors had nothing to correct and no rule was suggested. The second figure is a fresh run on later H-21 losses with no corrections in between; the difference is normal run-to-run variation, not learning. The correction, similar-case and rule path is covered by `tests/test_learning.py` and by the live correction on M2-03 (heater_fault corrected to sensor_fault).

## 5. Chatbot accuracy (50 questions)

Correct figure or code: **50/50 (100%)**; answered with citations: 50/50 (100%); safe refusals: 0; average 7.0 s per question.

| Question | Expected | Correct |
|---|---|---|
| What was the OEE of line L1 in September 2026? | 0.9271 | yes |
| What was the total loss in RM on line L1 in September 2026? | 30,447.87 | yes |
| Which machine on line L1 had the single biggest loss in September 2026? | M1-01 | yes |
| What was the OEE of line L2 in September 2026? | 0.9266 | yes |
| What was the total loss in RM on line L2 in September 2026? | 34,273.86 | yes |
| Which machine on line L2 had the single biggest loss in September 2026? | M2-03 | yes |
| What was the OEE of line L3 in September 2026? | 0.9299 | yes |
| What was the total loss in RM on line L3 in September 2026? | 21,009.93 | yes |
| Which machine on line L3 had the single biggest loss in September 2026? | M3-02 | yes |
| What was the OEE of line L1 in October 2026? | 0.9267 | yes |
| What was the total loss in RM on line L1 in October 2026? | 31,927.97 | yes |
| Which machine on line L1 had the single biggest loss in October 2026? | M1-01 | yes |
| What was the OEE of line L2 in October 2026? | 0.9233 | yes |
| What was the total loss in RM on line L2 in October 2026? | 37,085.43 | yes |
| Which machine on line L2 had the single biggest loss in October 2026? | M2-03 | yes |
| What was the OEE of line L3 in October 2026? | 0.9272 | yes |
| What was the total loss in RM on line L3 in October 2026? | 22,422.22 | yes |
| Which machine on line L3 had the single biggest loss in October 2026? | M3-02 | yes |
| What was the OEE of line L1 in November 2026? | 0.9149 | yes |
| What was the total loss in RM on line L1 in November 2026? | 34,215.57 | yes |
| Which machine on line L1 had the single biggest loss in November 2026? | M1-02 | yes |
| What was the OEE of line L2 in November 2026? | 0.9234 | yes |
| What was the total loss in RM on line L2 in November 2026? | 35,211.74 | yes |
| Which machine on line L2 had the single biggest loss in November 2026? | M2-03 | yes |
| What was the OEE of line L3 in November 2026? | 0.9227 | yes |
| What was the total loss in RM on line L3 in November 2026? | 22,287.42 | yes |
| Which machine on line L3 had the single biggest loss in November 2026? | M3-02 | yes |
| How many times did M1-01 stop because of alarm J-12 in November 2026? | 28 | yes |
| How many times did M1-02 stop because of alarm J-12 in November 2026? | 27 | yes |
| How many times did M1-03 stop because of alarm J-12 in November 2026? | 16 | yes |
| How many times did M2-01 stop because of alarm J-12 in November 2026? | 21 | yes |
| How many times did M2-02 stop because of alarm J-12 in November 2026? | 22 | yes |
| How many times did M2-03 stop because of alarm J-12 in November 2026? | 24 | yes |
| How many times did M3-01 stop because of alarm J-12 in November 2026? | 22 | yes |
| How many times did M3-02 stop because of alarm J-12 in November 2026? | 24 | yes |
| How many times did M3-03 stop because of alarm J-12 in November 2026? | 29 | yes |
| How many times did M2-03 stop on alarm H-21 in September 2026? | 3 | yes |
| How many times did M2-03 stop on alarm H-21 in October 2026? | 5 | yes |
| How many times did M2-03 stop on alarm H-21 in November 2026? | 9 | yes |
| What was the total amount of the 2026-09 electricity bill? | 43,892.78 | yes |
| What was the total amount of the 2026-10 electricity bill? | 45,553.51 | yes |
| What was the total amount of the 2026-11 electricity bill? | 52,266.44 | yes |
| How much idle energy in kWh did line L2 waste in October 2026? | 1,199.8 | yes |
| How much idle energy in kWh did line L2 waste in November 2026? | 3,598.3 | yes |
| How many kWh did line L1 use during shifts in November 2026? | 35,360.3 | yes |
| How many kWh did line L2 use during shifts in November 2026? | 56,012.8 | yes |
| How many kWh did line L3 use during shifts in November 2026? | 13,103.7 | yes |
| Which line had the highest total loss in RM in November 2026? | L2 | yes |
| What was the total loss on line L1 in November 2026? | refuse | yes |
| Show me the November 2026 electricity bill. | refuse | yes |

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
