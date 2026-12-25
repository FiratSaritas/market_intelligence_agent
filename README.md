# Global Investment Intelligence Agent

A GitHub Actions + Telegram evidence-led research system covering 100+ US-listed companies,
global businesses and ETFs. It collects daily market data, selected company fundamentals,
SEC filings/XBRL facts and global/company news, then sends the evidence to a configurable LLM
for investment-thesis synthesis.

## Setup

1. Replace the old project files in your `market-intelligence-agent` repository with this project.
2. GitHub → Settings → Secrets and variables → Actions → Secrets:
   - `TELEGRAM_BOT_TOKEN`: your regenerated bot token
   - `TELEGRAM_CHAT_ID`: your chat ID
   - `GROQ_API_KEY`: recommended LLM key, OR `GEMINI_API_KEY`
3. Under Actions → Variables, optionally set:
   - `LLM_PROVIDER` = `groq` or `gemini`
   - `LLM_MODEL` = `llama-3.3-70b-versatile` (Groq) or `gemini-2.5-flash` (Gemini)
   - `SEC_USER_AGENT` = `Your Name your@email.com` (real contact)
   - `WATCHLIST` = comma-separated ticker override
4. Enable Actions and run **Global Investment Intelligence → Run workflow** manually.

Never put API keys in source code. Use GitHub Secrets.

## Data and cadence

The workflow runs every four hours on weekdays and once daily near the US close. Price data
refreshes every run. Company fundamentals, SEC filings and company news are cached once per
UTC day. It monitors 100+ symbols and deeply researches the 25 with the strongest recent
absolute movement/relative-volume ranking. Set `MAX_DEEP_RESEARCH` in the workflow to change it.

## Sources and limitations

- SEC EDGAR: authoritative US filing metadata and XBRL facts, but not all foreign issuers file
  with the SEC and XBRL tags vary by company.
- Yahoo Finance through yfinance: broad convenience coverage, but data may be delayed,
  incomplete or unavailable; it is not a licensed institutional feed.
- GDELT: global-news discovery, not a complete news archive; headlines/snippets can be noisy.
- LLM: analyses supplied evidence, not a factual data source. It is instructed not to invent
  company plans, catalysts, prices or targets.
- No comprehensive X/Reddit/TikTok/Telegram scraping, options flow, licensed institutional
  ownership feed, earnings-call transcript database or normalized global fundamentals are
  included. Missing information is surfaced as a data gap.

Targets, entry zones and invalidation levels should be null when the evidence is insufficient.
The system is research support, not a substitute for checking primary sources and managing risk.

## Local test

```bash
pip install -r requirements.txt
export TELEGRAM_BOT_TOKEN="..."
export TELEGRAM_CHAT_ID="..."
export GROQ_API_KEY="..."
python -m agent
```
