# ⚡ DealPulse

**Sales call intelligence for Slack.** DealPulse reads your team's Google Meet sales calls, lets AI review every
call, checks Airtable to see who really paid, and answers questions about it right inside Slack.

> Built with free plans only: Groq AI, LangGraph, Slack, Airtable, Supabase, Google Drive, GitHub Actions and Streamlit.
> All people, calls and payments in this repo are made-up sample data for the fictional company *Northpeak Coaching*.

---

## What it does

**1 · Review every meeting, then send a Saturday scorecard**
- New Meet recordings and transcripts are picked up from Google Drive.
- If there is only audio, Groq Whisper turns it into text.
- The Groq model writes a short review: summary, main objection, what was agreed, next steps, mood.
- Every Saturday at 09:00 UTC, Slack gets a scorecard for each rep: **meetings · closed deals · close rate**.

**2 · Answer questions in Slack**
- `@DealPulse how many calls did Jake make this week?`
- `@DealPulse show me calls where pricing was the main objection`
- `@DealPulse summarize the call with Peter Collins`, then in the same thread: *was it closed?*
- Each answer links the calls it used (recording, date, rep, prospect).

**3 · Check payments in Airtable**
- A deal counts as **closed** only when a matching payment is in Airtable.
- Matching uses the email first, then the full name. The [write-up](docs/WRITEUP.md#2-how-payments-are-matched) explains the rules.
- When a deal becomes closed, Slack gets a short "deal closed" message.

## How the parts fit

```mermaid
flowchart LR
    A[Google Drive<br/>Meet Recordings] --> B(ingest)
    B -->|audio only| W[Groq Whisper]
    B --> L[Groq gpt-oss-120b<br/>call review]
    L --> DB[(Supabase<br/>Postgres)]
    AT[Airtable<br/>Deal Payments] --> S(airtable_sync) --> DB
    DB --> G{{LangGraph<br/>question bot}}
    G <--> SL[Slack]
    DB --> R(Saturday scorecard) --> SL
    DB --> UI[Streamlit app]
    GH[GitHub Actions<br/>timer] -.-> B & S & R
```

The question bot is a small LangGraph loop: **agent → tools → agent → … → answer**. Its 4 tools read the
database, so every number comes from real data and not from the AI's guess.

## Folder map

| Path | What is inside |
|---|---|
| `dealpulse/sources.py` | Reads meetings from Google Drive (or a local folder) |
| `dealpulse/analysis.py` | Whisper transcription + AI call review |
| `dealpulse/ingest.py` | Step 1 job: find → transcribe → review → save |
| `dealpulse/airtable_sync.py` | Payment matching rules |
| `dealpulse/agent.py` | LangGraph question bot and its tools |
| `dealpulse/slack_bot.py` | Slack bot (Socket Mode) |
| `dealpulse/report.py` | Saturday scorecard |
| `dealpulse/groq_limits.py` | Waits politely when the free Groq limit is reached |
| `app.py` | Streamlit web app (also keeps the Slack bot running) |
| `.github/workflows/` | Timers: every 6 hours, and Saturday morning |
| `scripts/generate_sample_data.py` | Makes the sample meetings and payments |
| `tests/` | Tests for the matching rules and the Groq waiting logic |

## Try it on your computer

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env                                   # add your keys (see the table below)

python -m dealpulse.cli seed-airtable                  # make the "Deal Payments" table with sample rows
python -m dealpulse.cli pipeline                       # review meetings + check payments
python -m dealpulse.cli report --dry-run               # see the Saturday scorecard
python -m dealpulse.cli ask "Which deals closed this month?"
streamlit run app.py                                   # web app + Slack bot
pytest -q
```

To make the sample files again: `python scripts/generate_sample_data.py --audio all`.

## Keys you need

| Service (free plan) | Create | Put in `.env` |
|---|---|---|
| Groq | API key | `GROQ_API_KEY` |
| Slack | App from `slack_manifest.yml`, add it to the report channel | `SLACK_BOT_TOKEN`, `SLACK_APP_TOKEN`, `SLACK_REPORT_CHANNEL` |
| Airtable | A base + personal access token (records read/write, schema read/write) | `AIRTABLE_TOKEN`, `AIRTABLE_BASE_ID`, `AIRTABLE_TABLE` |
| Supabase | A project → Connect → Session pooler link | `DATABASE_URL` |
| Google Cloud | Service account with Drive API, then share the Meet Recordings folder with it (Viewer) | `CALL_SOURCE=drive`, `GOOGLE_DRIVE_FOLDER_ID`, `GOOGLE_SERVICE_ACCOUNT_FILE` |

For the GitHub timers, add the same values under **Settings → Secrets and variables → Actions**
(the Google key goes in as `GOOGLE_SERVICE_ACCOUNT_JSON`).

## Screenshots

| Overview | Meetings |
|---|---|
| ![](docs/screenshots/1_overview.png) | ![](docs/screenshots/2_meetings.png) |
| **Payments** | **Activity** |
| ![](docs/screenshots/3_payments.png) | ![](docs/screenshots/4_activity.png) |
| **Ask** | |
| ![](docs/screenshots/5_ask.png) | |
