# Market Intelligence Agent — free GitHub starter

This is a starter monitoring system, not an autonomous trading system. It checks a configurable US-stock watchlist, reads recent global-news headlines, applies transparent keyword heuristics, and can send Telegram alerts. It does **not** place trades.

## What it does

- Runs automatically every 15 minutes through GitHub Actions (scheduled runs may be delayed by GitHub).
- Checks daily price changes for a default watchlist of large US companies and broad-market/sector ETFs.
- Searches the GDELT global news index for market and company headlines.
- Flags selected positive/negative catalyst language for human review.
- Stores a basic prediction/event ledger in `data/ledger.json`.
- Sends alerts to Telegram when credentials are configured.

## Important limitations

- **This first version is a rule-based prototype, not a sophisticated AI analyst.** Headline keywords can miss context, sarcasm, rumours, and subtle catalysts. It does not yet estimate calibrated event probabilities or stock-return probabilities. Those fields are deliberately left blank rather than inventing precision.
- Yahoo Finance data via `yfinance` is unofficial and may be delayed, incomplete, rate-limited, or unavailable. GDELT coverage is not exhaustive.
- GitHub scheduled workflows are best-effort, not a guaranteed real-time service. A 15-minute schedule does not guarantee an alert exactly every 15 minutes.
- The default watchlist is a manageable starting set, not every US-listed stock.
- This is for research alerts only. Verify sources and do your own due diligence; never trade automatically from these alerts.

## Setup (about 10–15 minutes)

### 1. Create a GitHub repository

1. Sign in at https://github.com/
2. Click **New repository**.
3. Name it `market-intelligence-agent`.
4. Choose **Private** if you want to keep the project private. GitHub Actions minutes are limited on private repositories; public repositories have more generous free usage, but their code and committed ledger are public. Do not put secrets in code either way.
5. Create the repository.

### 2. Upload these project files

On the repository page, use **Add file → Upload files** and upload the contents of this ZIP (not the ZIP file itself). Keep the `.github/workflows/monitor.yml` path intact. GitHub's web uploader may require you to create folders by uploading the files with their paths preserved; alternatively, use GitHub Desktop.

### 3. Create a Telegram bot

1. Open Telegram and message **@BotFather**.
2. Send `/newbot`, follow the prompts, and copy the bot token.
3. Open your new bot and press **Start** (or send `/start`).
4. To find your chat ID, open this address in a browser, replacing `YOUR_TOKEN` with the token:
   `https://api.telegram.org/botYOUR_TOKEN/getUpdates`
5. Find `"chat":{"id": ...}` in the response. That number is your chat ID. Do not share the token or paste it into the repository.

If `getUpdates` returns no messages, send `/start` to the bot again and refresh the address.

### 4. Add Telegram credentials as GitHub secrets

In your repository:
1. Go to **Settings → Secrets and variables → Actions**.
2. Under **Repository secrets**, click **New repository secret**.
3. Add `TELEGRAM_BOT_TOKEN` with the token from BotFather.
4. Add `TELEGRAM_CHAT_ID` with your chat ID.

### 5. Enable Actions and test

1. Open the **Actions** tab and enable workflows if GitHub asks.
2. Select **Market intelligence monitor**.
3. Click **Run workflow → Run workflow**.
4. Open the run and check the log. If configured correctly, Telegram alerts will arrive when new qualifying headlines are found. It may send nothing when no headlines meet the threshold.

## Optional settings

In **Settings → Secrets and variables → Actions → Variables**, add:

- `WATCHLIST`: comma-separated tickers, e.g. `AAPL,MSFT,NVDA,TSLA,SPY,QQQ`
- `ALERT_THRESHOLD`: reserved for a future configurable scoring threshold; currently not used by the starter.

The built-in default list contains 28 tickers. Keep the list reasonably sized.

## What I recommend building next

1. A proper event taxonomy (regulation, product launch, earnings, litigation, macro, geopolitics).
2. Company/event matching with source-quality and rumour verification.
3. Separate, calibrated probabilities for (a) the event occurring and (b) the stock rising over 1/5/10/30 trading days.
4. Entry/exit levels, risk/reward scenarios, and explicit WAIT when evidence is weak.
5. Outcome tracking and calibration reports.
6. An optional AI analysis provider with a strict free-tier budget and transparent source citations.

Do not treat the current headline score as a probability or a trade recommendation.
