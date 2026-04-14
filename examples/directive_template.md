# Daily Accountability Directive (Agent SOP)

> Drop this into your `directives/` folder if you're using Claude Code or a
> similar agent harness. It tells the agent what to do when you say "daily stats".

## Trigger

When the user says any of:
- "daily stats"
- "daily accountability"
- "stat time"

## Process

### Step 1 — Optional prefill

Before asking the user for numbers, pull whatever can be pulled automatically:

```bash
python3 daily_accountability.py prefill
```

This hits every configured prefill source (Cloudflare Workers, APIs) and prints
a JSON dict of whatever it found. Show the user the prefilled values so they
only have to type in what's missing.

### Step 2 — Ask for stats

Prompt the user in the same shape as `config.yaml`. Example:

```
What's today's numbers?

📧 Outreach: emails (prefilled: 731), positive replies, DMs, meetings booked
🎥 Content: looms sent
📞 Pipeline: calls, proposals, contracts
💰 Revenue: cash collected
🏋️ Gym:
📝 Notes:
```

Accept natural language — users will say things like "looms 5, calls 1, gym
upper, everything else 0". Parse it into a stats dict yourself.

### Step 3 — Post

```bash
python3 daily_accountability.py post --json '{
  "emails_sent": 731,
  "positive_replies": 0,
  "meetings_booked": 0,
  "looms_sent": 5,
  "sales_calls": 1,
  "cash_collected": 0,
  "gym": "upper",
  "notes": ""
}'
```

Running totals accumulate automatically for stats marked `running_total: true`
in `config.yaml`.

### Step 4 — Confirm

Report "Posted to Discord ✓". Nothing else. The user can read the diff.

## Troubleshooting

- **`DISCORD_WEBHOOK not set`** — fill in `.env`.
- **Prefill returns nothing** — a Worker URL is probably missing or auth is
  wrong. Run `python3 daily_accountability.py prefill` to see which source
  is failing.
- **Wrong stat format** — edit `config.yaml`, re-run. The script is config-
  driven, no code changes needed.

## Customization

- Add/remove stats: edit `config.yaml` → `stats:` block.
- Add a new prefill source: edit `config.yaml` → `prefill:` block. Add any
  new URL/token pairs to `.env`.
- Change output destination: currently supports Discord. Add a new handler
  in `daily_accountability.py` → `post_discord` as a starting point.
