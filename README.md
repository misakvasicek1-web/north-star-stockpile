# North Star Stockpile Monitor

A scheduled Discord webhook report for the Settlers III public Market. No Discord bot token, game login, paid server, or always-on PC required. The report is written in English.

## Installation (GitHub website, no coding required)

1. Create a free GitHub account if you do not already have one.
2. Create a **private** repository, e.g. `north-star-stockpile`. Initialize it with a README or enable the default branch by adding the first file.
3. Extract the ZIP. Upload the files `monitor.py`, `scan.js`, `shops.json`, `requirements.txt`, `test_monitor.py`, `test_scan.py`, `.gitignore` and this README to the root of your repository. (Add file → Upload files.) Do not upload the enclosing folder.
4. Add file → Create new file. Type the full filename `.github/workflows/stockpile.yml`. Copy the contents of the included workflow file from the extracted folder, then commit it to the default branch. The workflow must have that exact directory path.
5. On Discord, open the destination text channel (e.g. `#stockpile`) → Edit Channel → Integrations → Webhooks → New Webhook. Name it North Star Stockpile Monitor and copy its webhook URL.
6. In GitHub, go to your repository → Settings → Secrets and variables → Actions → New repository secret. Name it **DISCORD_WEBHOOK_URL**. Paste your webhook URL there. Never post that URL in chat, the repository source, screenshots, or public messages.
7. Open the Actions tab → North Star Stockpile Report → Run workflow. Check the first report appears in Discord and the job succeeds.

The workflow then runs every four hours (minute 17, UTC; the report date is shown in Prague time). GitHub schedules can be delayed. Standard private GitHub Free includes a monthly runner-minute quota; this workflow is capped at eight minutes per run. Six runs/day in a 31-day month is 186 runs, so at most 1,488 job minutes at that cap, before any manual runs and other account usage. Ensure other workloads and paid spending settings leave sufficient quota; if you run out, avoid paid overages by imposing a zero-spending budget or using no payment method, where supported. Actual usage is normally much lower if Chrome installs and the scan completes quickly.

## What it reports

- All 36 shop names from the supplied screenshots, including shops that were still opening.
- Current goods, currently published stock quantity, and trading status.
- Changes in item type and selling/buying mode, based on the last report.
- Net stock differences, not claimed sales, because shops may be restocked.
- Unknown or missing shops are flagged; missing stock is never treated as zero.
- If the market data is not live, a short warning is posted without replacing the last good observations.
- A long report is split into Discord-safe messages.

The item in each configuration entry is **only a starting reference**, never a search filter: the script scans the public tables for every displayed item and finds the watched shop by name. If a shop changes from Sand to something else, its new product appears in the next report. Names are matched case-insensitively; Ardveil is preferred only when duplicate shop names match.

## Edit the watchlist

Open `shops.json` in GitHub and edit it. Add new entries using the exact Minecraft shop name, e.g.:

```json
{"name":"NewShop123","initial_good":null}
```

Set `low_stock_threshold` to any integer threshold you prefer. Default is 64 units. It is not necessarily a stack for custom items.

Two opening-soon names were partly overlapping on the screenshots: `rawporkchopIN` and `RawHorseMEatIN`. Check their spelling in the game and correct them if needed. The starting goods are screenshot transcriptions, not live quantities. The first run verifies them.

## Optional local test

Install Python 3.12, then from the extracted directory:

```sh
python -m pip install -r requirements.txt
python -m playwright install chromium
python monitor.py --dry-run
python -m unittest -v
```

The current market HTML structure was inspected before writing the monitor. The local report logic passed five tests with mock records; the browser integration test is included but requires an installed working Chromium. A live end-to-end run on GitHub and a Discord delivery still need to be verified after setup; the runner must be able to access the public Settlers website and Discord. If the site changes its table markup, the monitor will report missing data or fail safely rather than assume zero stock.

No data is submitted to the game; this only reads the public market page. Changes that happen and reverse within the four-hour interval cannot be observed. The monitor cannot discover stocks that the public market does not publish.
