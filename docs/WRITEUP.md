# DealPulse – short write-up

## 1. Stack

| Job | Tool | Notes |
|---|---|---|
| Find meetings | Google Drive API (read-only service account) | Reads the *Meet Recordings* folder, where Google Meet saves recordings and transcripts. |
| Audio → text | Groq Whisper `whisper-large-v3-turbo` | Only when Meet made no transcript. Big files are shrunk with ffmpeg first. |
| Review each call | Groq `openai/gpt-oss-120b` | Returns JSON (checked with Pydantic): summary, what was agreed, main objection, why it didn't close, next steps, mood, key moments. Each call is reviewed once and saved. |
| Storage | Supabase Postgres (SQLAlchemy) | Tables `dp_reps`, `dp_calls`, `dp_runs`. Row Level Security is on. |
| Question bot | LangGraph: agent ↔ tools loop | 4 tools: `get_sales_stats`, `search_calls`, `get_call_details`, `search_transcript`. Numbers always come from the database. Memory per Slack thread for follow-ups. |
| Slack | Slack Bolt, Socket Mode | No public address needed. Answers mentions and direct messages in a thread. |
| Payments | Airtable API (pyairtable) | Reads the payments table once per run, about 1 API call per 100 rows. |
| Timers | GitHub Actions | Every 6 hours: new meetings + payment check. Saturday 09:00 UTC: scorecard. |
| Web app | Streamlit | Overview, meetings, ask, payments, activity log, and "run now" buttons. It also keeps the Slack bot online. |

**Groq free limit (8,000 tokens per minute).** DealPulse uses few tokens: short prompts, small tool results, and
old chat turns trimmed. A question costs about 2–4k tokens, and a call review about 2k. Before each call it checks
how much of the last minute's budget is used and waits if needed. If Groq still says "too many requests", it waits
the time Groq asks for and tries again. Every wait is shown in the web app, the logs, and once in the Slack thread.

**Words used everywhere.** *Closed* = a payment was found in Airtable. *Close rate* = closed deals ÷ meetings in the
same period. The Saturday scorecard covers the 7 days before it.

## 2. How payments are matched

The prospect's email comes from the **calendar invite** of the Meet call (the guest who is not on the company domain).

1. **Email.** Both emails are cleaned first: lower-case, spaces removed, `+tag` removed, dots ignored for Gmail.
   So `Peter.Collins@gmail.com ` and `petercollins@gmail.com` are the same person.
2. **Full name**, only if the email matched nobody (for example, they paid with a work email). Exact name, or a very
   close name (score 92 or more) when no other prospect is close (85 or more). If two prospects are close, the
   meeting is marked **needs review** and is not counted. A wrong "closed" is worse than a missing one.
3. **Dates.** The payment must be dated from 1 day before the call up to 30 days after it (`PURCHASE_WINDOW_DAYS`).
4. **One sale = one meeting.** If someone had two calls, the payment goes to the latest call before the payment.
   Instalments are added up, not counted as new deals.
5. **Refunds** are not counted. If a refund shows up later, the deal opens again on the next run.

**When nothing matches:**
- The meeting shows **awaiting payment** and is checked again every run, so late payments are found automatically.
- If the prospect said yes on the call but hasn't paid, the bot says "agreed on the call, no payment yet", which is
  useful for follow-ups.
- After 30 days with no payment, it becomes **no purchase**.
- **Payments with no meeting** (website orders, typos) are listed in the web app, so no sale gets lost.

`tests/test_matching.py` tests each of these cases. The sample data includes them too: email with capitals or
spaces, a payment from a different email (name match), a prospect with two calls, a refund, and website payments.

## 3. Monthly cost (about 100 calls a month, 6 reps)

| Item | Demo | Real use |
|---|---|---|
| Groq model (≈100 call reviews + ≈500 questions) | free | about $1–3 |
| Groq Whisper (only without Meet transcripts) | free | $0–3 |
| Supabase | free | $0 |
| GitHub Actions | free | $0 |
| Always-on host for the Slack bot + web app (Render / Railway / small VM) | runs locally | about $5–7 |
| Slack, Airtable, Google Workspace | already owned | already owned |
| **Total** | **$0** | **about $5–15 a month** |

Prices are approximate, based on Groq's public rates. Even with 10 times more calls, the AI cost stays under about $30 a month.

## 4. Going live

- **Slack:** install the app from `slack_manifest.yml` and swap the two tokens.
- **Google Meet:** share each rep's *Meet Recordings* folder (or a shared drive) with the service account, or turn on
  read-only domain-wide access. Guest emails then come from Google Calendar / the Meet API instead of the demo's
  `.meta.json` files. Only `sources.py` changes.
- **Airtable:** set `AIRTABLE_BASE_ID` and `AIRTABLE_TABLE` to your payments table. If your column names differ,
  change them at the top of `airtable_sync.py`.
