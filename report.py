import os
import html
import requests
from datetime import datetime, timezone


def split(text, n=3900):
    parts = []
    while len(text) > n:
        p = text.rfind("\n", 0, n)
        if p < 500:
            p = n
        parts.append(text[:p])
        text = text[p:].lstrip()
    if text:
        parts.append(text)
    return parts


def esc(value, fallback="Not available in this data pull"):
    if value is None or value == "":
        value = fallback
    return html.escape(str(value), quote=True)


def bullets(values, limit=4):
    if not isinstance(values, list):
        values = [values] if values else []
    return ["• " + esc(v) for v in values[:limit] if v not in (None, "")]


def source_links(sources, limit=3):
    out = []
    for source in (sources or [])[:limit]:
        if not isinstance(source, dict):
            continue
        url = source.get("url")
        title = source.get("title") or "Open source"
        if isinstance(url, str) and url.startswith(("https://", "http://")):
            out.append(f'<a href="{html.escape(url, quote=True)}">{esc(title)}</a>')
    return out


def make_report(r):
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    lines = [
        f"🌍 <b>GLOBAL INVESTMENT INTELLIGENCE</b> · {stamp}",
        "<i>Research desk briefing · evidence-led, catalyst-focused</i>",
        "",
    ]

    market = r.get("market_regime") or {}
    lines += [
        f"<b>THE TAPE · {esc(market.get('risk_level'), 'Mixed / insufficient signal')}</b>",
        esc(market.get("summary"), "The current data pull did not produce a market-regime narrative."),
    ]
    lines += bullets(market.get("evidence", []), 4)
    if market.get("what_changes_the_view"):
        lines += ["<b>What could change the call</b>"] + bullets(market["what_changes_the_view"], 3)

    lines += ["", "<b>🌐 GLOBAL DEVELOPMENTS</b>"]
    global_items = r.get("global_intelligence", []) or []
    if not global_items:
        lines.append("No material event was extracted from the available news feed in this run.")
    for item in global_items[:6]:
        lines += [
            "",
            f"<b>{esc(item.get('event'))}</b> · <i>{esc(item.get('status'), 'Status unclear')}</i>",
            esc(item.get("market_mechanism")),
        ]
        if item.get("time_horizon"):
            lines.append("<b>Horizon:</b> " + esc(item["time_horizon"]))
        if item.get("likely_winners"):
            lines.append("<b>Potential tailwinds:</b> " + esc(", ".join(map(str, item["likely_winners"][:5]))))
        if item.get("likely_losers"):
            lines.append("<b>Potential pressure:</b> " + esc(", ".join(map(str, item["likely_losers"][:5]))))
        lines += source_links(item.get("sources"), 2)

    lines += ["", "<b>🏭 SECTOR RADAR</b>"]
    sectors = r.get("sector_views", []) or []
    if not sectors:
        lines.append("Sector-level signal was not returned in this run.")
    for item in sectors[:6]:
        lines.append(f"<b>{esc(item.get('sector'))}</b> — {esc(item.get('view'))}")
        lines += bullets(item.get("drivers", []), 2)
        lines += ["Risk: " + esc(x) for x in (item.get("risks", []) or [])[:1]]

    lines += ["", "<b>🎯 HIGHEST-CONVICTION IDEAS</b>"]
    ideas = r.get("ranked_opportunities", []) or []
    if not ideas:
        lines.append(
            "No company-level idea was returned by the model. Check the Actions log "
            "for the LLM response and research coverage; this is not a market-wide "
            "conclusion that no opportunities exist."
        )

    for index, idea in enumerate(ideas[:8], 1):
        ticker = esc(idea.get("ticker"), "Ticker unavailable")
        company = esc(idea.get("company"), ticker)
        lines += [
            "",
            f"<b>{index}. {company} ({ticker}) · {esc(idea.get('action'), 'WATCH')}</b>",
            f"<b>Conviction:</b> {esc(idea.get('conviction'), '—')}/100 · <b>Horizon:</b> {esc(idea.get('horizon'))}",
        ]
        if idea.get("price") is not None:
            lines.append("<b>Observed price:</b> " + esc(idea["price"]))
        zone = idea.get("entry_zone") or {}
        if zone.get("low") is not None and zone.get("high") is not None:
            lines.append(f"<b>Scenario entry zone:</b> {esc(zone['low'])} – {esc(zone['high'])}")
        if idea.get("target") is not None:
            lines.append("<b>Scenario target:</b> " + esc(idea["target"]))
        lines += [
            "<b>THE THESIS</b>",
            esc(idea.get("thesis")),
            "<b>WHAT WE NEED TO SEE NEXT</b>",
        ] + bullets(idea.get("what_must_happen_next"), 3)
        lines += ["<b>COMPANY PLANS & CATALYSTS</b>"] + bullets(idea.get("company_plans_and_catalysts"), 3)
        lines += ["<b>FUNDAMENTAL EVIDENCE</b>"] + bullets(idea.get("fundamental_evidence"), 3)
        lines += [
            "<b>Valuation:</b> " + esc(idea.get("valuation_assessment")),
            "<b>Price action:</b> " + esc(idea.get("technical_context")),
            "<b>🐂 Bull case:</b> " + esc(idea.get("bull_case")),
            "<b>🐻 Bear case:</b> " + esc(idea.get("bear_case")),
            "<b>Thesis invalidation:</b> " + esc(idea.get("invalidation")),
        ]
        lines += ["⚠ " + esc(x) for x in (idea.get("thesis_breakers") or [])[:3]]
        lines += source_links(idea.get("sources"), 3)

    lines += ["", "<b>🛡 PORTFOLIO / RISK DESK</b>"]
    risk = r.get("portfolio_risk_notes", []) or []
    lines += bullets(risk, 7) or ["No portfolio-level risk notes were returned."]
    if r.get("data_gaps"):
        lines += ["", "<b>DATA QUALITY / GAPS</b>"] + bullets(r["data_gaps"], 6)

    lines += [
        "",
        "<i>Conviction measures strength of the available evidence, not probability of profit. "
        "Scenario levels are analytical estimates, not guaranteed outcomes.</i>",
    ]
    return "\n".join(lines)


def send_telegram(text):
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    chat = os.getenv("TELEGRAM_CHAT_ID")
    if not token or not chat:
        print(text)
        return
    for part in split(text):
        response = requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={
                "chat_id": chat,
                "text": part,
                "parse_mode": "HTML",
                "disable_web_page_preview": True,
            },
            timeout=30,
        )
        response.raise_for_status()
