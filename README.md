# Daily Accountability

A tiny, configurable daily-stats tracker. Pick which numbers you care about
(emails sent, calls booked, cash collected, gym, whatever), pre-fill them
from your own Cloudflare Workers or APIs, and post a formatted summary to
Discord. Keeps running totals and a local log.

No database. No vendor lock-in. No secrets in config files. Rip it apart
and customize it to fit your life.

## Install

```bash
git clone https://github.com/YOUR_USERNAME/daily-accountability-template.git
cd daily-accountability-template
pip install -r requirements.txt

cp .env.example .env               # fill in DISCORD_WEBHOOK
cp config.example.yaml config.yaml # pick your stats
```

Both `.env` and `config.yaml` are gitignored — safe to edit locally without
risk of committing secrets.

## Run it

```bash
# Post with values inline
python3 daily_accountability.py post --json '{
  "emails_sent": 50,
  "sales_calls": 2,
  "cash_collected": 1500,
  "gym": "pull day",
  "notes": "signed acme"
}'

# Interactive mode — prompts you for each stat
python3 daily_accountability.py post --interactive

# See what the prefill sources would return without posting
python3 daily_accountability.py prefill

# Dry-run: print the Discord message without sending
python3 daily_accountability.py post --json '{"emails_sent": 50}' --dry-run

# Show running totals
python3 daily_accountability.py totals
```

## Configure your stats

Everything about what gets tracked and how it's displayed lives in
`config.yaml`. Add, remove, or reorder stats — no code changes needed.

```yaml
stats:
  - key: emails_sent
    label: "Emails sent"
    emoji: "📧"
    group: "Outreach"
    prefill_from: instantly     # pulls from the `instantly` source below

  - key: cash_collected
    label: "Cash collected"
    emoji: "💰"
    group: "Revenue"
    type: currency
    running_total: true         # accumulates across days
```

Supported stat types:
- `number` (default) — integers
- `currency` — formatted as `$1,234`
- `text` — free-form string (gym, notes, etc.)

Mark any stat with `running_total: true` to auto-accumulate across days.

## Connect Cloudflare Workers / APIs

The `prefill` block in `config.yaml` tells the script which HTTP endpoints
to call before prompting you. Each source is a URL + headers + a map of
which JSON fields to pull into which stat keys.

```yaml
prefill:
  instantly:
    type: http
    url_env: INSTANTLY_PREFILL_URL            # read from .env
    method: GET
    headers:
      Authorization: "Bearer ${INSTANTLY_PREFILL_TOKEN}"   # read from .env
    extract:
      emails_sent: emails_sent
      positive_replies: replies
```

At run time the script:
1. Reads the URL from `$INSTANTLY_PREFILL_URL` in your `.env`
2. Expands `${INSTANTLY_PREFILL_TOKEN}` inside the headers from `.env`
3. Calls the endpoint
4. Pulls `emails_sent` and `replies` out of the JSON response
5. Pre-fills those stat fields

A ready-to-deploy Cloudflare Worker that wraps Instantly's API is in
[`examples/cloudflare_worker_instantly.js`](examples/cloudflare_worker_instantly.js).
Copy, paste, set secrets with `wrangler secret put`, deploy, done.

The same pattern works for any API — Loom, Cal.com, HubSpot, your own
internal dashboard, whatever. Write a tiny Worker that returns JSON, add
one entry to the `prefill` block, add one URL to `.env`.

## Layout

```
.
├── daily_accountability.py     # the script
├── config.example.yaml         # copy to config.yaml and edit
├── .env.example                # copy to .env and fill in
├── examples/
│   ├── cloudflare_worker_instantly.js
│   └── directive_template.md   # drop-in SOP for Claude Code / agent harnesses
├── requirements.txt
├── LICENSE
└── README.md
```

Runtime files:
- `data/totals.json` — running totals (auto-created, gitignored)
- `data/log.json` — last 365 daily entries (auto-created, gitignored)

## Safety

- `.env` and `config.yaml` are in `.gitignore` — they cannot be accidentally
  committed.
- Secrets (tokens, API keys) ONLY go in `.env`. Never in `config.yaml`.
- Config uses `${VAR}` substitution in header values so your token stays in
  `.env` even when referenced from a header string.
- Cloudflare Worker example uses a shared Bearer token so only you can hit
  the endpoint — never expose an Instantly/API key directly.
- No third-party analytics. The script only talks to the endpoints you
  configure.

## Automate it

Add a cron entry to run at the end of each work day:

```cron
0 22 * * 1-5 cd ~/daily-accountability-template && /usr/bin/python3 daily_accountability.py post --json '{}' >> data/cron.log 2>&1
```

With all stats coming from prefill sources, you get a no-touch daily
summary. Otherwise wire it into a shortcut/Alfred workflow/Raycast script
and hit one key each evening.

## License

MIT. Do whatever.
