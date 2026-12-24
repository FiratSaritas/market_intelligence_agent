import json
import os
import re
import hashlib
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.parse import quote

import requests
import yfinance as yf

ROOT = Path(__file__).resolve().parents[1]
LEDGER_PATH = ROOT / "data" / "ledger.json"
DEFAULT_WATCHLIST = [
    "AAPL","MSFT","NVDA","AMZN","GOOGL","META","TSLA","BRK-B","AVGO","LLY",
    "JPM","V","MA","WMT","XOM","COST","NFLX","AMD","ORCL","CRM",
    "SPY","QQQ","IWM","DIA","XLK","XLF","XLE","SMH"
]

# Transparent starter heuristics. These are not a trained predictive model.
POSITIVE = {
    "approval": 2, "approved": 2, "partnership": 1, "contract": 2,
    "record revenue": 2, "beats estimates": 2, "upgrade": 1,
    "launch": 1, "expansion": 1, "strong demand": 1, "fda approval": 3,
    "regulatory approval": 3, "profit": 1, "buyback": 1
}
NEGATIVE = {
    "investigation": -2, "lawsuit": -1, "recall": -2, "downgrade": -1,
    "misses estimates": -2, "missed estimates": -2, "layoffs": -1,
    "fine": -1, "ban": -3, "rejected": -2, "probe": -1,
    "data breach": -2, "fraud": -3, "bankruptcy": -4,
    "safety concerns": -2, "guidance cut": -3
}
HIGH_IMPACT = ("approval", "fda", "regulatory", "ban", "recall", "bankruptcy",
               "fraud", "investigation", "earnings", "guidance", "acquisition")

def utc_now():
    return datetime.now(timezone.utc)

def load_ledger():
    try:
        return json.loads(LEDGER_PATH.read_text())
    except Exception:
        return {"schema_version": 1, "predictions": [], "last_run_utc": None}

def save_ledger(ledger):
    LEDGER_PATH.parent.mkdir(parents=True, exist_ok=True)
    # Keep a bounded history so the repository does not grow indefinitely.
    ledger["predictions"] = ledger.get("predictions", [])[-3000:]
    ledger["last_run_utc"] = utc_now().isoformat()
    LEDGER_PATH.write_text(json.dumps(ledger, indent=2))

def get_watchlist():
    raw = os.getenv("WATCHLIST", "").strip()
    if not raw:
        return DEFAULT_WATCHLIST
    return list(dict.fromkeys(x.strip().upper() for x in raw.split(",") if x.strip()))[:100]

def fetch_prices(tickers):
    result = {}
    try:
        data = yf.download(
            tickers=tickers, period="5d", interval="1d",
            group_by="ticker", auto_adjust=True, progress=False,
            threads=True, timeout=20
        )
        for ticker in tickers:
            try:
                frame = data[ticker] if len(tickers) > 1 else data
                closes = frame["Close"].dropna()
                if len(closes) >= 2:
                    latest = float(closes.iloc[-1])
                    previous = float(closes.iloc[-2])
                    if previous:
                        result[ticker] = {
                            "price": round(latest, 2),
                            "daily_pct": round((latest / previous - 1) * 100, 2)
                        }
            except Exception:
                continue
    except Exception as exc:
        print(f"Price data warning: {exc}")
    return result

def fetch_news():
    # GDELT DOC API is a free global-news search endpoint; results can be incomplete.
    query = '(Tesla OR Nvidia OR Apple OR Microsoft OR Amazon OR Google OR Meta OR "Federal Reserve" OR tariffs OR "interest rates" OR regulation OR semiconductor OR oil)'
    url = "https://api.gdeltproject.org/api/v2/doc/doc"
    params = {
        "query": query,
        "mode": "ArtList",
        "format": "json",
        "sort": "DateDesc",
        "maxrecords": 50,
        "timespan": "24h"
    }
    try:
        response = requests.get(url, params=params, timeout=25,
                                headers={"User-Agent": "MarketIntelligenceStarter/1.0"})
        response.raise_for_status()
        return response.json().get("articles", [])
    except Exception as exc:
        print(f"News feed warning: {exc}")
        return []

def score_headline(title):
    text = (title or "").lower()
    score = 0
    matched = []
    for phrase, value in POSITIVE.items():
        if phrase in text:
            score += value
            matched.append(phrase)
    for phrase, value in NEGATIVE.items():
        if phrase in text:
            score += value
            matched.append(phrase)
    impact = any(term in text for term in HIGH_IMPACT)
    return max(-5, min(5, score)), matched, impact

def related_ticker(title, tickers):
    t = (title or "").lower()
    aliases = {
        "GOOGL": ("google", "alphabet"),
        "META": ("meta", "facebook", "instagram"),
        "AMZN": ("amazon", "aws"),
        "NVDA": ("nvidia",),
        "TSLA": ("tesla",),
        "AAPL": ("apple", "iphone"),
        "MSFT": ("microsoft", "azure"),
        "AVGO": ("broadcom",),
        "BRK-B": ("berkshire",),
        "LLY": ("eli lilly",),
        "JPM": ("jpmorgan", "jp morgan"),
    }
    for ticker in tickers:
        terms = aliases.get(ticker, (ticker.lower(),))
        if any(term in t for term in terms):
            return ticker
    return "MARKET"

def build_candidates(tickers, prices, articles, ledger):
    existing = {p.get("id") for p in ledger.get("predictions", [])}
    candidates = []
    for article in articles:
        title = article.get("title", "").strip()
        url = article.get("url", "")
        if not title or not url:
            continue
        score, matched, impact = score_headline(title)
        ticker = related_ticker(title, tickers)
        if score == 0 and not impact:
            continue
        key = hashlib.sha256((url + title).encode()).hexdigest()[:16]
        if key in existing:
            continue
        move = prices.get(ticker, {})
        daily = move.get("daily_pct")
        # Event occurrence probability is deliberately not fabricated from a headline.
        # Starter version leaves it unestimated until a calibrated event model exists.
        direction = "WAIT"
        rationale = "Catalyst detected; evidence is insufficient for a directional call."
        if score >= 2 and (daily is None or daily > -1.5):
            direction = "WATCH BUY"
            rationale = "Positive headline signals; wait for confirmation and valuation review."
        elif score <= -2:
            direction = "WATCH SELL"
            rationale = "Negative headline signals; verify the report and assess downside."
        if impact and abs(score) >= 3:
            direction = "URGENT REVIEW"
        candidates.append({
            "id": key,
            "timestamp_utc": utc_now().isoformat(),
            "ticker": ticker,
            "signal": direction,
            "headline_score": score,
            "matched_terms": matched,
            "headline": title[:300],
            "url": url,
            "price_at_alert": move.get("price"),
            "daily_change_pct": daily,
            "event_probability": None,
            "stock_up_probability": None,
            "status": "unscored",
            "rationale": rationale
        })
    return candidates

def format_alert(item):
    daily = item.get("daily_change_pct")
    price = item.get("price_at_alert")
    lines = [
        f"{item['ticker']} — {item['signal']}",
        f"Headline signal: {item['headline_score']:+d}/5",
        f"Price: {price if price is not None else 'unavailable'}"
        + (f" | daily: {daily:+.2f}%" if daily is not None else ""),
        item["rationale"],
        item["headline"],
        item["url"],
        "Starter heuristic only — not a verified BUY/SELL recommendation."
    ]
    return "\n".join(lines)

def send_telegram(messages):
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        print("Telegram not configured; printing alerts in workflow log.")
        for msg in messages:
            print("\n" + msg + "\n")
        return
    endpoint = f"https://api.telegram.org/bot{token}/sendMessage"
    for msg in messages[:8]:
        try:
            requests.post(endpoint, json={
                "chat_id": chat_id, "text": msg,
                "disable_web_page_preview": True
            }, timeout=15).raise_for_status()
        except Exception as exc:
            print(f"Telegram send warning: {exc}")

def main():
    tickers = get_watchlist()
    print(f"Monitoring {len(tickers)} tickers")
    prices = fetch_prices(tickers)
    articles = fetch_news()
    ledger = load_ledger()
    candidates = build_candidates(tickers, prices, articles, ledger)

    # Daily market snapshot summary is sent only if there are notable moves.
    movers = sorted(
        [(t, v["daily_pct"]) for t, v in prices.items() if abs(v["daily_pct"]) >= 3],
        key=lambda x: abs(x[1]), reverse=True
    )[:5]
    alerts = [format_alert(x) for x in candidates]
    if movers and not alerts:
        alerts.append("MARKET MOVE WATCH\n" + "\n".join(
            f"{t}: {pct:+.2f}% today" for t, pct in movers
        ) + "\nPrice changes alone are not a trade signal.")

    ledger["predictions"].extend(candidates)
    save_ledger(ledger)
    if alerts:
        send_telegram(alerts)
    else:
        print(f"No new catalyst alerts. Articles checked: {len(articles)}; prices: {len(prices)}")
    print(f"New ledger entries: {len(candidates)}")

if __name__ == "__main__":
    main()
