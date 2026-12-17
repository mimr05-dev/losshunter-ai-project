# Configuration reference

LossHunter has two configuration files:

- `config/factory.yaml`: describes the factory. It does not exist on a fresh download: the first admin creates it with the **Setup** wizard, and can change it later on **Factory settings**. Every change is validated, and the previous file is kept in `config/history/`. It is listed in `.gitignore`, because each factory has its own.
- `config/demo/factory.yaml`: the demo factory (Seri Maju Plastics, 3 lines, 9 machines). `simulate`, the tests and the evaluation always use this file, so changing your own settings never breaks them.
- `.env`: secrets and service settings. See `.env.example`.

## factory.yaml

### company

| Key | Meaning |
|---|---|
| `name` | Shown in reports and alerts |
| `timezone` | IANA time zone. Machine timestamps are read as local factory time, and the worker uses it for the report schedule |
| `currency` | Label only; all amounts are in this currency |

### shifts

A list of shifts. They must not add up to more than 24 hours, and a shift may cross midnight.

| Key | Meaning |
|---|---|
| `code` | Short code used in counts and notes, for example `A` |
| `start`, `end` | `HH:MM` |
| `break_minutes` | Planned break. It is removed from planned production time, so breaks never count as downtime |

`working_days` lists the days shifts run (`mon`...`sun`). Energy used on other days is checked for **idle energy**.

### tariff

| Key | Meaning |
|---|---|
| `peak_rate_rm_per_kwh`, `off_peak_rate_rm_per_kwh` | Energy rates |
| `peak_start`, `peak_end`, `peak_days` | When the peak rate applies |
| `max_demand_rm_per_kw` | Maximum demand charge, used in the mock bills |

Each 30-minute meter reading is priced at the rate in force at its start time.

### lines and machines

| Key | Meaning |
|---|---|
| `code` | Letters, digits, `-` and `_`. Must be unique, and must match the codes in your data files, REST calls and MQTT messages. Changing a code later separates old data from new |
| `ideal_cycle_seconds` | The fastest the machine should make one part. Drives performance and lost parts |
| `profit_per_part_rm` | Profit lost for each part not made |
| `material_cost_per_part_rm` | Added to profit for scrapped parts |
| `running_kw`, `idle_kw`, `standby_kw` | Typical draw when running, when stopped with heaters or hydraulics on, and when switched off at the panel. `standby_kw` is the allowance before idle energy counts as waste. The others are used for validation (a reading above 1.5 × `running_kw` × 0.5 h is rejected) and by the simulator |
| `standard_changeover_minutes` | Changeover time up to this is planned. Only the time **over** standard counts as downtime |

### alarm_codes

Code to description. Events with any other reason code are rejected, except the built-in reasons `changeover`, `planned_maintenance`, `no_order`, `break`, `weekend` and `manual_stop`.

### causes and actions

`causes` is the closed list the AI must choose from. Each cause lists the loss types it can explain, and the validator rejects any other cause. `unknown` must always exist. `actions` is the closed list of suggested action types.

### alerts

| Key | Default | Meaning |
|---|---|---|
| `long_stop_minutes` | 120 | One stop at least this long is urgent |
| `shift_loss_rm` | 800 | A machine's total loss in one shift at or above this is urgent |
| `baseline_multiplier` | 4.0 | A loss at least this many times the machine's baseline is urgent... |
| `baseline_min_rm` | 400 | ...if it is also at least this much |
| `baseline_days` | 28 | Window for the baseline: the median loss of the same type on the same machine |
| `min_loss_rm` | 20 | Smaller losses are not stored |
| `analyse_min_rm` | 150 | Downtime losses at least this big go to the AI cause finder (urgent and above-baseline losses always do) |
| `analyse_min_idle_rm` | 50 | The same for idle energy |

### learning

| Key | Meaning |
|---|---|
| `rule_suggestion_threshold` | Identical corrections (same machine, alarm, loss type and correct cause) needed before a rule is suggested. Minimum 2; a single correction never changes behaviour |
| `similar_cases` | Past corrections shown to the AI as examples |

### reports

| Key | Meaning |
|---|---|
| `monthly.enabled`, `monthly.day_of_month`, `monthly.hour` | The monthly loss report is built and sent for the previous month |
| `weekly.enabled`, `weekly.weekday`, `weekly.hour` | Optional weekly summary of the last 7 days. Off by default |
| `top_losses` | Number of ranked losses in each report |
| `oee_target` | Shown next to OEE on the dashboard and in reports |
| `email_recipients` | Who receives reports and urgent alert emails |
| `telegram` | Also post a short report summary to Telegram |

After changing cycle times, prices or limits, recalculate past losses on the settings page or with `python -m losshunter.cli detect --start YYYY-MM-DD --end YYYY-MM-DD`.

## .env

| Setting | Default | Meaning |
|---|---|---|
| `DATABASE_URL` | localhost:5434 | SQLAlchemy URL |
| `LLM_PROVIDER` | `openai` | `openai`, `azure_openai`, `anthropic`, `google_genai`, `ollama` or `none` |
| `LLM_MODEL` | `gpt-6-luna` | Model name for that provider |
| `LLM_REASONING_EFFORT` | `low` | Passed to OpenAI reasoning models |
| `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GOOGLE_API_KEY` | empty | The key for the provider you chose. With no key, the AI parts fall back safely |
| `OLLAMA_BASE_URL` | localhost:11434 | For a local model |
| `EMBEDDING_PROVIDER` | `openai` | `openai`, or `local` for the built-in hashing model that needs no key |
| `LANGFUSE_*` | empty | Tracing; off when empty |
| `JWT_SECRET` | empty | 32+ random characters. Without it, a temporary secret is used and logins end when the API restarts |
| `ACCESS_TOKEN_MINUTES` | 480 | Session length |
| `EMAIL_CHECK_DELIVERABILITY` | false | `true` checks the email domain has mail servers (needs internet) |
| `INGEST_API_KEY` | empty | Key for machines posting data. When empty, only logged-in managers and admins can load data |
| `RATE_LIMIT_*` | 120 / 10 / 20 / 10 | Requests per minute per client: default, auth, chat, upload |
| `LOGIN_MAX_FAILURES`, `LOGIN_LOCKOUT_MINUTES` | 5 / 15 | Account lockout |
| `MAX_UPLOAD_MB`, `MAX_UPLOAD_ROWS` | 10 / 200000 | Upload limits |
| `SMTP_*`, `TELEGRAM_*`, `WEBHOOK_URL` | empty | Notifications. Email and Telegram go to `data/outbox` when not set |
| `MQTT_*` | localhost:1884 | Broker for the MQTT adapter |
| `WORKER_INTERVAL_SECONDS` | 300 | How often the worker detects, explains and alerts |
| `TRUST_FORWARDED_FOR` | true | Use the browser IP the Nuxt server forwards for rate limits and the audit log. Keep the API port private when this is on |
