
import os
import json
import hashlib
from datetime import datetime, timezone
from pathlib import Path

import requests
import yfinance as yf

ROOT = Path(__file__).resolve().parents[1]
LEDGER_FILE = ROOT / "data" / "ledger.json"

WATCHLIST_DEFAULT = [
    "NVDA", "TSLA", "AMD", "PLTR", "AVGO", "SMCI",
    "MSTR", "COIN", "HOOD", "SOFI", "AAPL", "MSFT",
    "AMZN", "META", "GOOGL", "NFLX", "ARM", "APP",
    "CRWD", "IONQ", "RKLB", "ASTS", "HIMS", "LLY",
    "SPY", "QQQ", "DIA", "IWM"
]

ALIASES = {
    "NVDA": ["nvidia"],
    "TSLA": ["tesla"],
    "AMD": ["amd", "advanced micro devices"],
    "PLTR": ["palantir"],
    "AVGO": ["broadcom"],
    "SMCI": ["super micro"],
    "MSTR": ["strategy", "microstrategy"],
    "COIN": ["coinbase"],
    "HOOD": ["robinhood"],
    "SOFI": ["sofi"],
    "AAPL": ["apple", "iphone"],
    "MSFT": ["microsoft", "azure"],
    "AMZN": ["amazon", "aws"],
    "META": ["meta", "facebook", "instagram"],
    "GOOGL": ["google", "alphabet"],
    "NFLX": ["netflix"],
    "ARM": ["arm holdings"],
    "APP": ["applovin"],
    "CRWD": ["crowdstrike"],
    "IONQ": ["ionq", "quantum computing"],
    "RKLB": ["rocket lab"],
    "ASTS": ["ast spacemobile"],
    "HIMS": ["hims"],
    "LLY": ["eli lilly"],
}

POSITIVE = {
    "approval": 3, "approved": 3, "partnership": 2,
    "contract": 2, "record revenue": 3, "beats estimates": 3,
    "strong earnings": 3, "upgrade": 2, "launch": 1,
    "expansion": 1, "strong demand": 2, "fda approval": 4,
    "regulatory approval": 4, "buyback": 1,
    "acquisition": 2, "profit": 1, "guidance raised": 3,
    "breakthrough": 2, "major customer": 2
}

NEGATIVE = {
    "investigation": -3, "lawsuit": -2, "recall": -3,
    "downgrade": -2, "misses estimates": -3,
    "missed estimates": -3, "fine": -2, "ban": -4,
    "rejected": -3, "probe": -2, "data breach": -3,
    "fraud": -4, "bankruptcy": -5, "safety concerns": -3,
    "guidance cut": -4, "resignation": -2,
    "layoffs": -1, "weak demand": -2, "export restrictions": -3,
    "sanctions": -2, "antitrust": -2
}

GLOBAL_TERMS = [
    "federal reserve", "interest rates", "inflation",
    "tariffs", "trade war", "china", "taiwan",
    "ukraine", "russia", "middle east", "oil prices",
    "election", "sanctions", "central bank",
    "government shutdown", "geopolitical"
]

def now():
    return datetime.now(timezone.utc)

def load_ledger():
    try:
        return json.loads(LEDGER_FILE.read_text())
    except Exception:
        return {
            "predictions": [],
            "last_briefing_date": None,
            "last_social_check": None
        }

def save_ledger(data):
    LEDGER_FILE.parent.mkdir(parents=True, exist_ok=True)
    data["predictions"] = data.get("predictions", [])[-3000:]
    LEDGER_FILE.write_text(json.dumps(data, indent=2))

def get_watchlist():
    raw = os.getenv("WATCHLIST", "").strip()
    if not raw:
        return WATCHLIST_DEFAULT
    return list(dict.fromkeys(
        ticker.strip().upper()
        for ticker in raw.split(",")
        if ticker.strip()
    ))[:100]

def fetch_prices(tickers):
    result = {}
    symbols = list(dict.fromkeys(
        tickers + ["SPY", "QQQ", "DIA", "IWM", "^VIX"]
    ))

    try:
        data = yf.download(
            symbols,
            period="5d",
            interval="1d",
            group_by="ticker",
            auto_adjust=True,
            progress=False,
            threads=True
        )

        for ticker in symbols:
            try:
                frame = data[ticker] if len(symbols) > 1 else data
                closes = frame["Close"].dropna()

                if len(closes) >= 2:
                    latest = float(closes.iloc[-1])
                    previous = float(closes.iloc[-2])

                    if previous:
                        result[ticker] = {
                            "price": round(latest, 2),
                            "change": round(
                                (latest / previous - 1) * 100, 2
                            )
                        }
            except Exception:
                continue

    except Exception as error:
        print("Price data error:", error)

    return result

def fetch_news():
    query = (
        '(Tesla OR Nvidia OR Apple OR Microsoft OR Amazon OR '
        'Google OR Meta OR Palantir OR AMD OR Broadcom OR '
        '"Federal Reserve" OR tariffs OR inflation OR regulation OR '
        'sanctions OR "interest rates" OR semiconductor OR '
        '"artificial intelligence" OR oil OR elections OR '
        'geopolitics OR "trade war")'
    )

    try:
        response = requests.get(
            "https://api.gdeltproject.org/api/v2/doc/doc",
            params={
                "query": query,
                "mode": "ArtList",
                "format": "json",
                "sort": "DateDesc",
                "maxrecords": 75,
                "timespan": "24h"
            },
            timeout=25
        )
        response.raise_for_status()
        return response.json().get("articles", [])

    except Exception as error:
        print("News feed error:", error)
        return []

def find_ticker(title, watchlist):
    text = title.lower()

    for ticker in watchlist:
        names = ALIASES.get(ticker, [ticker.lower()])
        if any(name in text for name in names):
            return ticker

    return "GLOBAL"

def score_news(title):
    text = title.lower()
    score = 0
    matched = []

    for phrase, points in POSITIVE.items():
        if phrase in text:
            score += points
            matched.append(phrase)

    for phrase, points in NEGATIVE.items():
        if phrase in text:
            score += points
            matched.append(phrase)

    return max(-10, min(10, score)), matched

def fetch_social(tickers):
    results = {}

    # Public Stocktwits streams. Availability and rate limits vary.
    for ticker in tickers[:8]:
        try:
            url = (
                "https://api.stocktwits.com/api/2/streams/"
                f"symbol/{ticker}.json"
            )
            response = requests.get(url, timeout=12)

            if response.status_code != 200:
                continue

            messages = response.json().get("messages", [])
            bullish = 0
            bearish = 0
            total = 0

            for message in messages:
                total += 1
                sentiment = (
                    message.get("entities", {})
                    .get("sentiment", {})
                )
                basic = sentiment.get("basic")

                if basic == "Bullish":
                    bullish += 1
                elif basic == "Bearish":
                    bearish += 1

            classified = bullish + bearish

            if classified:
                results[ticker] = {
                    "bullish": bullish,
                    "bearish": bearish,
                    "total": total,
                    "percentage": round(
                        bullish / classified * 100
                    )
                }

        except Exception as error:
            print(f"Social feed warning for {ticker}: {error}")

    return results

def market_mood(prices):
    spy = prices.get("SPY", {}).get("change")
    qqq = prices.get("QQQ", {}).get("change")
    dia = prices.get("DIA", {}).get("change")
    vix = prices.get("^VIX", {}).get("change")

    values = [x for x in [spy, qqq, dia] if x is not None]

    if not values:
        return "UNKNOWN", "Market data unavailable."

    average = sum(values) / len(values)

    if average > 0.8:
        mood = "BULLISH"
        description = "Buyers are showing strength across major indices."
    elif average < -0.8:
        mood = "BEARISH"
        description = "Selling pressure is visible across major indices."
    else:
        mood = "MIXED"
        description = "The broad market has no clear direction."

    if vix is not None and vix > 10:
        description += " Volatility is elevated."

    return mood, description

def format_market(prices):
    labels = {
        "SPY": "S&P 500 ETF",
        "QQQ": "Nasdaq 100 ETF",
        "DIA": "Dow Jones ETF",
        "IWM": "Russell 2000 ETF",
        "^VIX": "Volatility index"
    }

    lines = []

    for ticker, label in labels.items():
        item = prices.get(ticker)
        if item:
            lines.append(
                f"{label}: {item['change']:+.2f}%"
            )

    return "\n".join(lines) or "Market data unavailable."

def format_social(social):
    if not social:
        return "Social sentiment data unavailable."

    lines = []

    for ticker, data in social.items():
        pct = data["percentage"]

        if pct >= 65:
            mood = "Bullish"
        elif pct <= 35:
            mood = "Bearish"
        else:
            mood = "Mixed"

        lines.append(
            f"{ticker}: {mood} | {pct}% bullish "
            f"({data['bullish']} bullish / "
            f"{data['bearish']} bearish)"
        )

    return "\n".join(lines)

def build_daily_briefing(prices, social, articles, watchlist):
    mood, explanation = market_mood(prices)

    relevant = []
    seen = set()

    for article in articles:
        title = article.get("title", "").strip()
        if not title or title in seen:
            continue

        ticker = find_ticker(title, watchlist)
        score, matched = score_news(title)

        if ticker != "GLOBAL" or any(
            term in title.lower() for term in GLOBAL_TERMS
        ):
            seen.add(title)
            relevant.append((ticker, title, score, article.get("url", "")))

    relevant.sort(key=lambda x: abs(x[2]), reverse=True)

    lines = [
        "🌍 YOUR GLOBAL MARKET BRIEFING",
        f"📅 {now().strftime('%d %b %Y, %H:%M UTC')}",
        "",
        f"MARKET MOOD: {mood}",
        explanation,
        "",
        "📊 MARKET SNAPSHOT",
        format_market(prices),
        "",
        "💬 SOCIAL MEDIA MOOD",
        format_social(social),
        "",
        "📰 NEWS & WORLD DEVELOPMENTS"
    ]

    if relevant:
        for ticker, title, score, url in relevant[:7]:
            tag = ticker if ticker != "GLOBAL" else "WORLD"
            lines.append(f"\n{tag} | News score: {score:+d}/10")
            lines.append(title[:220])
            if url:
                lines.append(url)
    else:
        lines.append("No significant matching headlines found.")

    lines += [
        "",
        "🎯 MY DESK VIEW",
        "I am looking for short-term momentum, high-growth catalysts "
        "and opportunities where the potential reward justifies the risk.",
        "I will not chase a move simply because a stock is rising.",
        "",
        "⚠️ Social sentiment and headline scores are indicators, "
        "not proof of future price direction.",
        "Research signals only — not personalised financial advice."
    ]

    return "\n".join(lines)[:3900]

def build_event_alert(article, watchlist, prices):
    title = article.get("title", "").strip()
    url = article.get("url", "")

    if not title or not url:
        return None

    ticker = find_ticker(title, watchlist)
    score, matched = score_news(title)

    if abs(score) < 2:
        return None

    if ticker == "GLOBAL":
        return None

    move = prices.get(ticker, {})
    price = move.get("price", "Unavailable")
    change = move.get("change")

    if score >= 3:
        verdict = "🔥 BUY WATCH"
        view = "Positive catalyst detected. Watch for confirmation and a sensible entry."
    elif score <= -3:
        verdict = "🚨 SELL / AVOID WATCH"
        view = "Negative catalyst detected. Reassess downside and exposure."
    else:
        verdict = "👀 WAIT"
        view = "Early signal. More evidence is needed."

    key = hashlib.sha256(url.encode()).hexdigest()[:16]

    return {
        "id": key,
        "ticker": ticker,
        "score": score,
        "title": title,
        "url": url,
        "price": price,
        "change": change,
        "verdict": verdict,
        "view": view,
        "timestamp": now().isoformat()
    }

def format_event(item):
    change = item["change"]
    move = (
        f"{change:+.2f}% today"
        if change is not None else "Daily change unavailable"
    )

    return "\n".join([
        f"🚨 CATALYST ALERT — {item['ticker']}",
        item["verdict"],
        "",
        f"Headline score: {item['score']:+d}/10",
        f"Price: {item['price']} | {move}",
        "",
        item["view"],
        "",
        item["title"],
        item["url"],
        "",
        "This is an automated research signal, not a trade instruction."
    ])

def send_telegram(message):
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()

    if not token or not chat_id:
        print("Telegram not configured.")
        print(message)
        return

    try:
        response = requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={
                "chat_id": chat_id,
                "text": message,
                "disable_web_page_preview": True
            },
            timeout=20
        )

        if not response.ok:
            print("Telegram error details:", response.text)

        response.raise_for_status()
        print("Telegram message sent successfully.")

    except Exception as error:
        print("Telegram send warning:", error)

def main():
    watchlist = get_watchlist()
    ledger = load_ledger()

    print("Aggressive short-term market analyst starting.")
    print("Monitoring", len(watchlist), "stocks.")

    prices = fetch_prices(watchlist)
    articles = fetch_news()

    # Send one full briefing per UTC day.
    today = now().date().isoformat()

    if ledger.get("last_briefing_date") != today:
        social = fetch_social(watchlist)

        briefing = build_daily_briefing(
            prices, social, articles, watchlist
        )
        send_telegram(briefing)

        ledger["last_briefing_date"] = today
        ledger["last_social_check"] = now().isoformat()

    # Identify new company-specific catalyst headlines.
    existing = {
        item.get("id")
        for item in ledger.get("predictions", [])
    }

    alerts = []

    for article in articles:
        item = build_event_alert(article, watchlist, prices)

        if not item or item["id"] in existing:
            continue

        ledger.setdefault("predictions", []).append(item)
        existing.add(item["id"])
        alerts.append(format_event(item))

    # Notify on unusually large daily moves.
    for ticker in watchlist:
        item = prices.get(ticker)
        if not item:
            continue

        change = item["change"]

        if abs(change) >= 5:
            alerts.append(
                f"⚡ UNUSUAL MOVE — {ticker}\n"
                f"Daily move: {change:+.2f}%\n"
                "Momentum is elevated. Check the catalyst, liquidity "
                "and downside before considering a trade.\n"
                "A price move alone is not a BUY or SELL signal."
            )

    # Avoid sending too many messages in one run.
    for message in alerts[:5]:
        send_telegram(message)

    if not alerts:
        print("No new catalyst alerts.")

    save_ledger(ledger)

    print("New catalyst alerts:", len(alerts))
    print("Monitoring complete.")

if __name__ == "__main__":
    main()

