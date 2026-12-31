"""North Star Stockpile Monitor — scheduled, read-only market lookup."""
from __future__ import annotations

import argparse
from collections import defaultdict
import datetime as dt
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
MARKET_URL = "https://wiki.settlers-mc.org/market.html"
STATE = ROOT / ".monitor-state.json"
CONFIG = ROOT / "shops.json"


def fetch_market():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            page = browser.new_page(timezone_id="UTC", locale="en-GB")
            page.goto(MARKET_URL, wait_until="domcontentloaded", timeout=60_000)
            page.wait_for_selector("#mk-items tr.mk-row", timeout=60_000)
            return page.evaluate((ROOT / "scan.js").read_text(encoding="utf-8"))
        finally:
            browser.close()


def load_json(path, default=None):
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def norm(s):
    return str(s or "").strip().casefold()


def stock_number(value):
    s = str(value).strip().replace(",", "").replace(" ", "").replace("\u00a0","")
    return int(s) if re.fullmatch(r"\d+", s) else None


def clean_discord(s):
    # Prevent markdown formatting or mentions in shop names and website text.
    return str(s or "").replace("\n", " ").replace("`", "'").replace("@", "@\u200b")


def choose_shop(rows, name, preferred_region):
    matches = [r for r in rows if norm(r.get("name")) == norm(name)]
    if not matches:
        return None, "not listed"
    if len(matches) > 1:
        local = [r for r in matches if norm(r.get("region")) == norm(preferred_region)]
        if len(local) == 1:
            return local[0], None
        if local:
            matches = local
        exact = [r for r in matches if r.get("name") == name]
        if len(exact) == 1:
            return exact[0], None
        return None, "ambiguous shop name"
    return matches[0], None



def sale_time(text, now):
    """Parse the market's English, minute-resolution date in browser UTC."""
    match = re.fullmatch(r"(\d{1,2})\s+([A-Za-z]{3}),\s*(\d{1,2}):(\d{2})", str(text).strip())
    if not match:
        return None
    d, month, hour, minute = match.groups()
    months = "jan feb mar apr may jun jul aug sep oct nov dec".split()
    if month.lower() not in months:
        return None
    for year in (now.year, now.year - 1):
        try:
            candidate = dt.datetime(year, months.index(month.lower()) + 1,
                                    int(d), int(hour), int(minute), tzinfo=dt.timezone.utc)
        except ValueError:
            continue
        if candidate <= now:
            return candidate
    return None


def recorded_sales(config, scan, old, state, now):
    """Count only independently reported sales, not stock reductions."""
    if "trades" not in scan:
        return []
    if scan.get("trade_tables") == 0:
        return ["**Recorded sales · last ~4 hours**", "⚠️ No public trade tables could be read; sales are unverified."]
    cutoff = (now - dt.timedelta(hours=4)).replace(second=0, microsecond=0)
    watched = {norm(e["name"]): e["name"] for e in config["shops"]}
    totals = defaultdict(int)
    invalid = 0
    for sale in scan["trades"]:
        key = norm(sale.get("name"))
        if key not in watched:
            continue
        region = (state.get(key, {}).get("region") or old.get(key, {}).get("region")
                  or config.get("preferred_region"))
        if not region or norm(sale.get("region")) != norm(region):
            continue
        quantity = sale.get("quantity")
        stamp = sale_time(sale.get("when"), now)
        if stamp is None or not isinstance(quantity, int) or quantity <= 0 or not sale.get("good"):
            invalid += 1
            continue
        if cutoff <= stamp <= now:
            totals[(key, sale["good"])] += quantity
    lines = ["**Recorded sales · last ~4 hours**"]
    if totals:
        for (key, good), qty in sorted(totals.items(), key=lambda pair: (list(watched).index(pair[0][0]), pair[0][1])):
            lines.append(f"💰 `{clean_discord(watched[key])}` — {clean_discord(good)} — **at least {qty:,} sold**")
    else:
        lines.append("No sales found in the published recent trades.")
    lines.append("ℹ️ Market shows up to 10 latest trades per item; actual sales can be higher. Stock changes are separate.")
    if invalid or scan.get("trade_warnings") or scan.get("failures"):
        lines.append("⚠️ Some trade data could not be verified.")
    return lines

def prepare_report(config, scan, old, now=None):
    state = dict(old)
    lines = []
    changes = []
    missing = 0
    threshold = int(config.get("low_stock_threshold", 64))
    for entry in config["shops"]:
        name = entry["name"]
        key = norm(name)
        previous = old.get(key) or {}
        match, issue = choose_shop(scan["rows"], name, config.get("preferred_region"))
        label = f"`{clean_discord(name)}`"
        prior_good = previous.get("good") or entry.get("initial_good")
        if issue:
            missing += 1
            if issue == "not listed" and scan.get("failures"):
                issue = "not verified (partial market scan)"
            last = f" · last known goods: {clean_discord(prior_good)}" if prior_good else ""
            lines.append(f"⚪ {label} — {issue}{last}")
            continue
        good = match["good"]
        mode = match["mode"]
        status = match["status"]
        qty = stock_number(match["stock"])
        # The market withholds stock for buying shops; do not pretend it is zero.
        if norm(mode) == "buying":
            qty = None
        if norm(mode) == "buying":
            icon = "🔵"
            stock_display = f"buying · {clean_discord(status)} · stock not published"
        elif qty is None:
            icon = "⚪"
            stock_display = f"stock unavailable · {clean_discord(status)}"
        elif qty == 0:
            icon = "🔴"
            stock_display = "**0** · sold out"
        elif norm(status) != "open":
            icon = "🟠"
            stock_display = f"**{qty:,}** · {clean_discord(status)}"
        elif qty < threshold:
            icon = "🟡"
            stock_display = f"**{qty:,}** · low stock"
        else:
            icon = "🟢"
            stock_display = f"**{qty:,}**"
        if prior_good and norm(prior_good) != norm(good):
            changes.append(f"🔄 {label}: {clean_discord(prior_good)} → **{clean_discord(good)}**")
        elif previous.get("mode") and norm(previous["mode"]) != norm(mode):
            changes.append(f"🔄 {label}: {clean_discord(previous['mode'])} → **{clean_discord(mode)}**")
        suffix = ""
        if qty is not None and norm(prior_good) == norm(good) and isinstance(previous.get("stock"),int):
            diff = qty - previous["stock"]
            if diff:
                suffix = f" ({diff:+,} net)"
        lines.append(f"{icon} {label} — {clean_discord(good)} — {stock_display}{suffix}")
        state[key] = {"good":good, "mode":mode, "stock":qty, "status":status, "region":match["region"]}
    # Remove entries that were intentionally removed from the configured watchlist.
    state = {norm(e["name"]):state[norm(e["name"])] for e in config["shops"] if norm(e["name"]) in state}
    now_utc = (now or dt.datetime.now(dt.timezone.utc)).astimezone(dt.timezone.utc)
    now = now_utc.astimezone(ZoneInfo("Europe/Prague"))
    header = [
        "## 📦 North Star Stockpile Report",
        f"{now:%d %b %Y, %H:%M %Z} · {len(lines)} watched shops",
        f"{len(lines)-missing} listed · {missing} not verified/listed · [Market]({MARKET_URL})"
    ]
    if scan.get("failures"):
        header.append(f"⚠️ Partial scan: {len(scan['failures'])} item pages could not be verified. Missing shops are not marked as sold out.")
    if changes:
        header.extend(["**Goods / trading changes**", *changes])
    header.extend(recorded_sales(config, scan, old, state, now_utc))
    header.append("**Current stockpile**")
    return header+lines, state


def chunks(lines, limit=1900):
    chunks_out = []
    current = ""
    for line in lines:
        # Keep each line together for readability. All normal shop lines are short.
        if len(line) > limit:
            raise ValueError("A report line exceeded the Discord message limit")
        candidate = current + ("\n" if current else "") + line
        if len(candidate.encode("utf-16-le")) // 2 > limit:
            if current:
                chunks_out.append(current)
            current = line
        else:
            current = candidate
    if current:
        chunks_out.append(current)
    return chunks_out


def send_webhook(url, messages):
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https" or parsed.hostname not in ("discord.com", "discordapp.com") or not parsed.path.startswith("/api/webhooks/"):
        raise ValueError("DISCORD_WEBHOOK_URL must be an HTTPS Discord webhook URL")
    for content in messages:
        data = json.dumps({
            "username":"North Star Stockpile Monitor",
            "content":content,
            "allowed_mentions":{"parse":[]}
        }).encode("utf-8")
        for attempt in range(3):
            try:
                req = urllib.request.Request(url, data=data, headers={"Content-Type":"application/json","User-Agent":"NorthStarStockpile/1.0"})
                with urllib.request.urlopen(req, timeout=30) as resp:
                    if not 200 <= resp.status < 300:
                        raise RuntimeError(f"Discord returned HTTP {resp.status}")
                break
            except urllib.error.HTTPError as error:
                if error.code == 429 and attempt < 2:
                    try:
                        delay = float(json.loads(error.read()).get("retry_after", 2))
                    except Exception:
                        delay = 2
                    time.sleep(min(max(delay,1),30))
                    continue
                raise RuntimeError(f"Discord returned HTTP {error.code}") from None
            except urllib.error.URLError:
                raise RuntimeError("Could not reach Discord") from None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="Print report without posting or saving state")
    args = parser.parse_args()
    webhook = os.environ.get("DISCORD_WEBHOOK_URL","").strip()
    if not args.dry_run and not webhook:
        sys.exit("Set the DISCORD_WEBHOOK_URL secret before posting")
    config = load_json(CONFIG)
    if not config or not config.get("shops"):
        sys.exit("No shops configured in shops.json")
    previous = load_json(STATE, {}) or {}
    try:
        scan = fetch_market()
    except Exception as error:
        # Do not destroy saved observations when the source is offline.
        print("Market lookup failed:", type(error).__name__, file=sys.stderr)
        if not args.dry_run:
            send_webhook(webhook, ["⚠️ **North Star Stockpile Monitor:** Market data could not be verified. No stock values were updated. The next scheduled check will retry."])
        return 1
    lines, new_state = prepare_report(config, scan, previous)
    messages = chunks(lines)
    print(f"Scanned {scan['scanned_items']} items; {len(scan['rows'])} shop rows; {len(scan.get('failures', []))} incomplete item views.")
    if args.dry_run:
        print("\n\n".join(messages))
    else:
        send_webhook(webhook, messages)
        STATE.write_text(json.dumps(new_state,indent=2,ensure_ascii=False)+"\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
