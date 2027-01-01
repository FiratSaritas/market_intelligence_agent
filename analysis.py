import json
import os
import time
import requests


SYSTEM_PROMPT = """
You are the lead analyst of a high-performing global long/short equity research desk.
Write like a sharp, experienced broker and hedge-fund analyst: clear, energetic,
specific, commercially aware and intellectually honest. Avoid generic boilerplate,
empty hype, repetitive phrases and robotic disclaimers.

Analyze the supplied data, not imaginary live information. Separate:
1) reported/observed facts,
2) company management guidance (only if actually present),
3) third-party news or analyst estimates,
4) your own inference.

Use concrete numbers, dates, percentages and named catalysts when the input supports
them. Explain WHY a development matters for revenue, margins, cash flow, valuation
or sentiment. For each company, make a useful call even if evidence is incomplete:
BUY / WATCH / AVOID / HOLD. Low evidence should reduce conviction, not erase all
analysis. Never invent a price, target, management quote, financial result or source.
If no target can be defended, set target to null and explain what valuation input is
missing. Entry zones must be calculated from the observed price and explicitly
labelled as analytical scenarios, not market quotes.

Return ONE valid JSON object only. No markdown fences or text outside JSON.
Use exactly these top-level keys:
market_regime, global_intelligence, sector_views, ranked_opportunities,
watchlist_changes, portfolio_risk_notes, data_gaps.

market_regime:
{"risk_level":"Risk-on / Neutral / Risk-off","summary":"2-4 useful sentences",
 "evidence":["..."],"what_changes_the_view":["..."]}

global_intelligence: array of objects:
{"event":"...","status":"Confirmed / Reported / Developing / Unclear",
 "market_mechanism":"Explain transmission to markets",
 "likely_winners":["..."],"likely_losers":["..."],
 "time_horizon":"...","sources":[{"title":"...","url":"..."}]}

sector_views: array:
{"sector":"...","view":"...","drivers":["..."],"risks":["..."]}

ranked_opportunities: array, ideally one object for each supplied company:
{"company":"...","ticker":"...","action":"BUY / WATCH / AVOID / HOLD",
 "conviction":0,"horizon":"...","price":null,
 "entry_zone":{"low":null,"high":null},
 "target":null,"invalidation":"...",
 "thesis":"A concise but substantive investment thesis.",
 "what_must_happen_next":["..."],
 "company_plans_and_catalysts":["..."],
 "fundamental_evidence":["..."],
 "valuation_assessment":"...",
 "technical_context":"...",
 "bull_case":"...","bear_case":"...",
 "thesis_breakers":["..."],
 "sources":[{"title":"...","url":"..."}]}

watchlist_changes: array of concise strings.
portfolio_risk_notes: array of concise strings.
data_gaps: array of concise strings.

Important:
- Do not output an empty ranked_opportunities array merely because some fields are
  missing. Analyze each supplied company using the price/returns, snapshot,
  business summary, news and SEC facts available.
- If the company data is genuinely sparse, give a WATCH call with low conviction
  and say precisely what needs verification.
- Use company_news and global_news. Do not treat a headline alone as proof.
- For global intelligence, only discuss events actually present in the news input.
- Do not duplicate generic market commentary for every company.
- conviction is evidence strength on a 0-100 scale, not probability of profit.
- Return valid JSON with all required top-level keys, even if some arrays are empty.
"""


def _request_body(model, payload):
    return {
        "model": model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": (
                    "Analyze this research packet and return the JSON report "
                    "specified in the system instructions:\n"
                    + json.dumps(payload, ensure_ascii=False, default=str)
                ),
            },
        ],
        "temperature": 0.35,
        "max_tokens": 6500,
        "response_format": {"type": "json_object"},
    }


def call_llm(payload):
    api_key = os.getenv("GROQ_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("GROQ_API_KEY is not configured.")

    url = "https://api.groq.com/openai/v1/chat/completions"
    model = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    body = _request_body(model, payload)

    for attempt in range(5):
        try:
            response = requests.post(url, headers=headers, json=body, timeout=150)

            if response.status_code == 429:
                retry_after = response.headers.get("Retry-After")
                try:
                    delay = float(retry_after)
                except (TypeError, ValueError):
                    delay = min(30 * (2 ** attempt), 240)
                if attempt == 4:
                    raise RuntimeError(
                        f"Groq rate limit persisted. Response: {response.text[:1500]}"
                    )
                print(f"Groq rate limited; retrying in {delay:.0f}s.")
                time.sleep(delay)
                continue

            if response.status_code >= 400:
                raise RuntimeError(
                    f"Groq HTTP {response.status_code}: {response.text[:3000]}"
                )

            data = response.json()
            raw = data["choices"][0]["message"]["content"]
            result = json.loads(raw)

            if not isinstance(result, dict):
                raise RuntimeError("LLM returned JSON, but it was not an object.")

            required = [
                "market_regime", "global_intelligence", "sector_views",
                "ranked_opportunities", "watchlist_changes",
                "portfolio_risk_notes", "data_gaps",
            ]
            for key in required:
                result.setdefault(key, {} if key == "market_regime" else [])

            if not isinstance(result["ranked_opportunities"], list):
                result["ranked_opportunities"] = []
            return result

        except (requests.exceptions.Timeout,
                requests.exceptions.ConnectionError) as exc:
            if attempt == 4:
                raise RuntimeError(f"Groq connection failed after retries: {exc}")
            delay = min(10 * (2 ** attempt), 120)
            print(f"Groq connection issue; retrying in {delay}s.")
            time.sleep(delay)

    raise RuntimeError("Groq request failed after all retries.")
