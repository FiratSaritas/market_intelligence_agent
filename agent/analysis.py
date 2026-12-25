import os,json,re,requests

SYSTEM="""You are a rigorous global-equity research analyst. Use only supplied evidence; never invent
facts, prices, links, company plans, earnings dates or metrics. Distinguish verified facts,
management guidance, credible reporting, market-implied expectations and hypotheses.
Investigate business model, operating performance, management priorities and future plans,
capacity/product roadmaps, contracts, competition, financial quality, valuation, balance sheet,
catalysts and thesis breakers. Ask what must happen next for outperformance and what is priced in.
Targets and entry zones must be derived from supplied evidence and explicit assumptions; if
insufficient evidence, return null. No forced BUY calls. Return JSON only:
{"market_regime":{"summary":"","risk_level":"LOW|MODERATE|HIGH","evidence":[]},
"global_intelligence":[{"event":"","date":"","status":"FACT|REPORT|HYPOTHESIS","market_mechanism":"",
"likely_winners":[],"likely_losers":[],"sources":[{"title":"","url":""}]}],
"sector_views":[{"sector":"","view":"","drivers":[],"risks":[]}],
"ranked_opportunities":[{"ticker":"","company":"","action":"BUY|HOLD|SELL|AVOID|WATCHLIST",
"horizon":"DAYS-WEEKS|WEEKS-MONTHS|MONTHS-YEARS","price":null,"entry_zone":{"low":null,"high":null},
"target":null,"invalidation":null,"conviction":1,"thesis":"","what_must_happen_next":[],
"company_plans_and_catalysts":[],"fundamental_evidence":[],"valuation_assessment":"",
"technical_context":"","bull_case":"","bear_case":"","thesis_breakers":[],"missing_data":[],
"sources":[{"title":"","url":""}]}],
"watchlist_changes":[{"ticker":"","reason":""}],"portfolio_risk_notes":[],"data_gaps":[]}
At most 8 ideas. Conviction measures evidence strength, not profit probability."""

def call_llm(payload):
    prompt=json.dumps(payload,ensure_ascii=False,default=str)
    provider=os.getenv("LLM_PROVIDER","groq").lower()
    if provider=="gemini" or (not os.getenv("GROQ_API_KEY") and os.getenv("GEMINI_API_KEY")):
        key=os.getenv("GEMINI_API_KEY")
        if not key: return {"error":"Set GEMINI_API_KEY or GROQ_API_KEY in GitHub Secrets"}
        model=os.getenv("LLM_MODEL","gemini-2.5-flash")
        url=f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
        r=requests.post(url,json={"systemInstruction":{"parts":[{"text":SYSTEM}]},"contents":[{"parts":[{"text":prompt}]}],
          "generationConfig":{"temperature":0.15,"responseMimeType":"application/json"}},timeout=180)
        r.raise_for_status(); raw=r.json()["candidates"][0]["content"]["parts"][0]["text"]
    else:
        key=os.getenv("GROQ_API_KEY")
        if not key: return {"error":"Set GROQ_API_KEY or GEMINI_API_KEY in GitHub Secrets"}
        model=os.getenv("LLM_MODEL","llama-3.3-70b-versatile")
        r=requests.post("https://api.groq.com/openai/v1/chat/completions",
          headers={"Authorization":f"Bearer {key}"},
          json={"model":model,"temperature":0.15,"response_format":{"type":"json_object"},
          "messages":[{"role":"system","content":SYSTEM},{"role":"user","content":prompt}]},timeout=180)
        r.raise_for_status(); raw=r.json()["choices"][0]["message"]["content"]
    try: return json.loads(raw)
    except Exception:
        m=re.search(r"\\{.*\\}",raw,re.S)
        return json.loads(m.group(0)) if m else {"error":"LLM returned invalid JSON","excerpt":raw[:1000]}
