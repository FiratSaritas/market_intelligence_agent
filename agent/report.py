import os,requests
from datetime import datetime,timezone

def split(text,n=3900):
    out=[]
    while len(text)>n:
        p=text.rfind("\n",0,n)
        if p<500: p=n
        out.append(text[:p]); text=text[p:].lstrip()
    if text: out.append(text)
    return out

def fmt(x): return str(x if x is not None else "Not supported by available data")

def make_report(r):
    L=[f"🌐 <b>GLOBAL INVESTMENT INTELLIGENCE</b> · {datetime.now(timezone.utc):%Y-%m-%d %H:%M UTC}",""]
    m=r.get("market_regime",{})
    L += [f"<b>MARKET REGIME · {fmt(m.get('risk_level'))}</b>",fmt(m.get("summary"))]
    L += ["• "+fmt(x) for x in m.get("evidence",[])[:5]]
    L += ["","<b>GLOBAL INTELLIGENCE</b>"]
    for x in r.get("global_intelligence",[])[:6]:
        L += [f"• <b>{fmt(x.get('event'))}</b> [{fmt(x.get('status'))}]",fmt(x.get("market_mechanism"))]
        if x.get("likely_winners"): L.append("Potential beneficiaries: "+", ".join(x["likely_winners"][:5]))
        if x.get("likely_losers"): L.append("Potential pressure: "+", ".join(x["likely_losers"][:5]))
        for s in x.get("sources",[])[:2]:
            if s.get("url"): L.append(f'<a href="{s["url"]}">{fmt(s.get("title","Source"))}</a>')
    L += ["","<b>SECTOR VIEWS</b>"]
    for x in r.get("sector_views",[])[:5]:
        L.append(f"• <b>{fmt(x.get('sector'))}</b>: {fmt(x.get('view'))}")
        L += ["  + "+fmt(y) for y in x.get("drivers",[])[:2]]
        L += ["  − "+fmt(y) for y in x.get("risks",[])[:1]]
    L += ["","<b>RANKED OPPORTUNITIES</b>"]
    ideas=r.get("ranked_opportunities",[])
    if not ideas: L.append("No idea cleared the evidence threshold in this research run.")
    for i,x in enumerate(ideas[:8],1):
        L += ["",f"<b>{i}. {fmt(x.get('company'))} ({fmt(x.get('ticker'))}) · {fmt(x.get('action'))}</b>",
          f"Conviction {fmt(x.get('conviction'))}/100 · {fmt(x.get('horizon'))}"]
        if x.get("price") is not None: L.append("Observed price: "+fmt(x["price"]))
        z=x.get("entry_zone") or {}
        if z.get("low") is not None and z.get("high") is not None: L.append(f"Entry zone: {z['low']} – {z['high']}")
        if x.get("target") is not None: L.append("Scenario target: "+fmt(x["target"]))
        if x.get("invalidation") is not None: L.append("Thesis invalidation: "+fmt(x["invalidation"]))
        for title,key in [("THESIS","thesis"),("WHAT MUST HAPPEN NEXT","what_must_happen_next"),
          ("COMPANY PLANS / CATALYSTS","company_plans_and_catalysts"),("FUNDAMENTAL EVIDENCE","fundamental_evidence")]:
            L.append("<b>"+title+"</b>")
            v=x.get(key,[])
            L += ["• "+fmt(y) for y in (v[:4] if isinstance(v,list) else [v])]
        L += ["<b>Valuation</b>: "+fmt(x.get("valuation_assessment")),
          "<b>Technical</b>: "+fmt(x.get("technical_context")),
          "<b>Bull case</b>: "+fmt(x.get("bull_case")),"<b>Bear case</b>: "+fmt(x.get("bear_case"))]
        L += ["⚠ "+fmt(y) for y in x.get("thesis_breakers",[])[:3]]
        L += [f'<a href="{s["url"]}">{fmt(s.get("title","Source"))}</a>' for s in x.get("sources",[])[:3] if s.get("url")]
    L += ["","<b>PORTFOLIO / RISK DESK</b>"]+["• "+fmt(x) for x in r.get("portfolio_risk_notes",[])[:7]]
    if r.get("data_gaps"): L += ["","<b>DATA GAPS</b>"]+["• "+fmt(x) for x in r["data_gaps"][:6]]
    L += ["","<i>Evidence-led research. Conviction is evidence strength, not probability of profit.</i>"]
    return "\n".join(L)

def send_telegram(text):
    token=os.getenv("TELEGRAM_BOT_TOKEN"); chat=os.getenv("TELEGRAM_CHAT_ID")
    if not token or not chat: print(text); return
    for part in split(text):
        r=requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
          json={"chat_id":chat,"text":part,"parse_mode":"HTML","disable_web_page_preview":True},timeout=30)
        r.raise_for_status()
