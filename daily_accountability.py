#!/usr/bin/env python3
"""
Daily Accountability — configurable daily-stats poster.

Reads stats definitions from config.yaml, optionally prefills values from
HTTP endpoints (e.g. Cloudflare Workers), and posts a formatted message
to a Discord webhook. Running totals and a local log are tracked in data/.

Secrets go in .env. Never put secrets in config.yaml.

Usage:
  python3 daily_accountability.py post --json '{"emails_sent": 50, "cash_collected": 1000}'
  python3 daily_accountability.py post --interactive
  python3 daily_accountability.py prefill
  python3 daily_accountability.py totals
"""

import argparse
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

try:
    import requests
    import yaml
    from dotenv import load_dotenv
except ImportError as exc:
    print(f"Missing dependency: {exc}. Run: pip install -r requirements.txt")
    sys.exit(1)

ROOT = Path(__file__).parent
load_dotenv(ROOT / ".env")

CONFIG_PATH = ROOT / "config.yaml"
DATA_DIR = ROOT / "data"
TOTALS_FILE = DATA_DIR / "totals.json"
LOG_FILE = DATA_DIR / "log.json"


def load_config():
    if not CONFIG_PATH.exists():
        sys.exit(
            f"Error: {CONFIG_PATH.name} not found.\n"
            "Copy config.example.yaml to config.yaml and edit it."
        )
    with open(CONFIG_PATH) as f:
        return yaml.safe_load(f) or {}


def load_json(path, default):
    if path.exists():
        with open(path) as f:
            return json.load(f)
    return default


def save_json(path, data):
    DATA_DIR.mkdir(exist_ok=True)
    with open(path, "w") as f:
        json.dump(data, f, indent=2)


def expand_env(value):
    """Expand ${VAR} references in strings using os.environ."""
    if not isinstance(value, str):
        return value
    return re.sub(r"\$\{([A-Z0-9_]+)\}", lambda m: os.getenv(m.group(1), ""), value)


def expand_env_dict(d):
    return {k: expand_env(v) for k, v in (d or {}).items()}


def dotted_get(obj, path):
    """Fetch obj[a][b][c] from a dotted string 'a.b.c'. Supports $. prefix."""
    if not path:
        return None
    path = path.lstrip("$").lstrip(".")
    cur = obj
    for part in path.split("."):
        if isinstance(cur, dict):
            cur = cur.get(part)
        elif isinstance(cur, list):
            try:
                cur = cur[int(part)]
            except (ValueError, IndexError):
                return None
        else:
            return None
    return cur


def run_prefill_source(name, source):
    """Call an HTTP prefill source and return a dict of extracted values."""
    if source.get("type") != "http":
        return {}
    url_env = source.get("url_env")
    url = os.getenv(url_env, "") if url_env else source.get("url", "")
    if not url:
        return {}
    method = (source.get("method") or "GET").upper()
    headers = expand_env_dict(source.get("headers") or {})
    body = source.get("body")
    try:
        resp = requests.request(
            method,
            url,
            headers=headers,
            json=body if body is not None else None,
            timeout=15,
        )
        resp.raise_for_status()
        data = resp.json()
    except Exception as exc:
        print(f"[prefill:{name}] skipped — {exc}")
        return {}

    extracted = {}
    for stat_key, path in (source.get("extract") or {}).items():
        val = dotted_get(data, path)
        if val is not None:
            extracted[stat_key] = val
    if extracted:
        print(f"[prefill:{name}] {extracted}")
    return extracted


def run_all_prefills(config):
    out = {}
    for name, source in (config.get("prefill") or {}).items():
        out.update(run_prefill_source(name, source))
    return out


def coerce_value(stat, raw):
    stype = stat.get("type", "number")
    if stype == "text":
        return "" if raw is None else str(raw)
    if stype == "currency":
        try:
            return float(raw)
        except (TypeError, ValueError):
            return 0.0
    try:
        return int(float(raw))
    except (TypeError, ValueError):
        return 0


def build_values(config, raw):
    values = {}
    for stat in config.get("stats", []):
        key = stat["key"]
        values[key] = coerce_value(stat, raw.get(key))
    return values


def update_running_totals(config, values):
    totals = load_json(TOTALS_FILE, {})
    for stat in config.get("stats", []):
        if stat.get("running_total"):
            key = stat["key"]
            totals[key] = (totals.get(key) or 0) + (values.get(key) or 0)
    totals["_last_updated"] = datetime.now().isoformat()
    save_json(TOTALS_FILE, totals)
    return totals


def append_log(values, totals):
    log = load_json(LOG_FILE, [])
    log.append({
        "timestamp": datetime.now().isoformat(),
        "values": values,
        "totals": {k: v for k, v in totals.items() if not k.startswith("_")},
    })
    log = log[-365:]
    save_json(LOG_FILE, log)


def format_stat(stat, value):
    emoji = stat.get("emoji", "")
    label = stat.get("label", stat["key"])
    stype = stat.get("type", "number")
    if stype == "currency":
        display = f"${value:,.0f}" if value else "$0"
    elif stype == "text":
        display = value or "—"
    else:
        display = str(value)
    prefix = f"{emoji} " if emoji else ""
    return f"{prefix}{label}: {display}"


def format_message(config, values, totals):
    title = config.get("title", "Daily Accountability")
    date_str = datetime.now().strftime("%Y-%m-%d")
    lines = [f"🎯 **{title}** — {date_str}", ""]

    groups = {}
    order = []
    for stat in config.get("stats", []):
        group = stat.get("group", "Stats")
        if group not in groups:
            groups[group] = []
            order.append(group)
        groups[group].append(stat)

    for group in order:
        lines.append(f"**{group}**")
        for stat in groups[group]:
            lines.append(format_stat(stat, values.get(stat["key"])))
        lines.append("")

    running = [
        (stat, totals.get(stat["key"], 0))
        for stat in config.get("stats", [])
        if stat.get("running_total")
    ]
    if running:
        lines.append("**Running Totals**")
        for stat, total in running:
            label = stat.get("label", stat["key"])
            if stat.get("type") == "currency":
                lines.append(f"• {label}: ${total:,.0f}")
            else:
                lines.append(f"• {label}: {total}")
        lines.append("")

    return "\n".join(lines).rstrip()


def post_discord(message, webhook_url, dry_run=False):
    if dry_run:
        print("[dry-run] would POST to Discord:\n")
        print(message)
        return True
    resp = requests.post(webhook_url, json={"content": message}, timeout=15)
    if resp.status_code not in (200, 204):
        print(f"Discord error {resp.status_code}: {resp.text}")
        return False
    return True


def interactive_prompt(config, prefilled):
    """Ask the user for each stat value, showing any prefilled defaults."""
    print(f"\n📋 {config.get('title', 'Daily Accountability')} — enter your stats")
    print("(press enter to accept default)\n")
    values = {}
    for stat in config.get("stats", []):
        key = stat["key"]
        default = prefilled.get(key, "" if stat.get("type") == "text" else 0)
        label = stat.get("label", key)
        raw = input(f"  {label} [{default}]: ").strip()
        values[key] = raw if raw else default
    return values


def cmd_post(args, config):
    raw = {}
    if args.json:
        raw = json.loads(args.json)

    prefilled = run_all_prefills(config) if not args.no_prefill else {}
    for k, v in prefilled.items():
        raw.setdefault(k, v)

    if args.interactive:
        raw = interactive_prompt(config, raw)

    values = build_values(config, raw)
    totals = update_running_totals(config, values)
    append_log(values, totals)

    message = format_message(config, values, totals)
    print(message)
    print()

    webhook_env = (
        (config.get("outputs") or {}).get("discord", {}).get("webhook_env", "DISCORD_WEBHOOK")
    )
    webhook_url = os.getenv(webhook_env)
    if not webhook_url:
        sys.exit(f"Error: {webhook_env} not set in .env")

    ok = post_discord(message, webhook_url, dry_run=args.dry_run)
    print("✓ Posted to Discord" if ok and not args.dry_run else "✓ Done")


def cmd_prefill(args, config):
    data = run_all_prefills(config)
    print(json.dumps(data, indent=2))


def cmd_totals(args, config):
    totals = load_json(TOTALS_FILE, {})
    print(json.dumps(totals, indent=2))


def cmd_set_total(args, config):
    totals = load_json(TOTALS_FILE, {})
    totals[args.key] = args.value
    save_json(TOTALS_FILE, totals)
    print(f"Set {args.key} = {args.value}")


def build_parser():
    p = argparse.ArgumentParser(description="Configurable daily-stats poster.")
    sub = p.add_subparsers(dest="command")

    p_post = sub.add_parser("post", help="Post today's stats")
    p_post.add_argument("--json", type=str, help="JSON dict of stat values")
    p_post.add_argument("--interactive", "-i", action="store_true", help="Prompt for each stat")
    p_post.add_argument("--no-prefill", action="store_true", help="Skip prefill HTTP calls")
    p_post.add_argument("--dry-run", action="store_true", help="Print message, don't post")

    sub.add_parser("prefill", help="Run prefill sources and print result")
    sub.add_parser("totals", help="Show running totals")

    p_set = sub.add_parser("set-total", help="Manually set a running total")
    p_set.add_argument("key", type=str)
    p_set.add_argument("value", type=float)

    return p


def main():
    parser = build_parser()
    args = parser.parse_args()
    config = load_config()

    if args.command == "post":
        cmd_post(args, config)
    elif args.command == "prefill":
        cmd_prefill(args, config)
    elif args.command == "totals":
        cmd_totals(args, config)
    elif args.command == "set-total":
        cmd_set_total(args, config)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
