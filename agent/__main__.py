import os,json,time,traceback
from pathlib import Path
from datetime import datetime,timezone
from .sources import get_watchlist,fetch_market_data,fetch_company_snapshot,fetch_company_news,fetch_global_news,fetch_sec_data
from .analysis import call_llm
from .report import make_report,send_telegram

def read(path,default):
    try: return json.loads(Path(path).read_text())
    except Exception: return default
def save(path,data): Path(path).write_text(json.dumps(data,indent=2,ensure_ascii=False,default=str))

def main():
    now=datetime.now(timezone.utc); symbols=get_watchlist()
    cache=read("data/research_cache.json",{}); ledger=read("data/thesis_ledger.json",{"theses":{}})
    print(f"Universe {len(symbols)} | started {now.isoformat()}")
    market=fetch_market_data(symbols); assets=market.get("assets",{})
    # Rotate deep research toward recent movers and high relative volume.
    ranked=[]
    for t in symbols:
        p=assets.get(t,{})
        score=abs(p.get("return_1m_pct") or 0)*.45+abs(p.get("return_5d_pct") or 0)*.35+max(0,(p.get("volume_vs_20d") or 1)-1)*2
        ranked.append((score,t))
    ranked.sort(reverse=True)
    deep=[t for _,t in ranked[:int(os.getenv("MAX_DEEP_RESEARCH","100"))]]
    global_news=fetch_global_news(); companies=[]; today=now.date().isoformat()
    for t in deep:
        item=cache.get(t,{})
        if item.get("research_date")!=today:
            snap=fetch_company_snapshot(t); name=snap.get("longName",t)
            item={"research_date":today,"snapshot":snap,"news":fetch_company_news(t,name),"sec":fetch_sec_data(t)}
            cache[t]=item; time.sleep(.15)
        companies.append({"ticker":t,"market_data":assets.get(t,{}),"company_snapshot":item.get("snapshot",{}),
          "company_news":item.get("news",[]),"sec_filings_and_facts":item.get("sec",{})})
    shared={"generated_at":now.isoformat(),"market_data_source":market.get("source"),
      "universe_size":len(symbols),"deep_research_count":len(companies),
      "market_benchmarks":{k:v for k,v in assets.items() if k in ["SPY","QQQ","IWM","DIA","GLD","TLT","UUP","CL=F","GC=F","^VIX"]},
      "global_news":global_news,"prior_thesis_ledger":ledger.get("theses",{})}
    # Keep each LLM request within a manageable context while covering the full 100-company set.
    batches=[companies[i:i+20] for i in range(0,len(companies),20)]
    results=[]
    for batch_no,batch in enumerate(batches,1):
        payload={**shared,"batch_number":batch_no,"batch_count":len(batches),"companies":batch}
        partial=call_llm(payload)
        if partial.get("error"): raise RuntimeError(partial["error"])
        results.append(partial)
    result=results[0] if results else {"ranked_opportunities":[]}
    all_ideas=[]; all_sectors=[]; all_changes=[]; all_risks=[]; all_gaps=[]
    for partial in results:
        all_ideas.extend(partial.get("ranked_opportunities",[]))
        all_sectors.extend(partial.get("sector_views",[]))
        all_changes.extend(partial.get("watchlist_changes",[]))
        all_risks.extend(partial.get("portfolio_risk_notes",[]))
        all_gaps.extend(partial.get("data_gaps",[]))
    all_ideas.sort(key=lambda x: int(x.get("conviction") or 0),reverse=True)
    result["ranked_opportunities"]=all_ideas[:8]
    result["sector_views"]=all_sectors[:8]
    result["watchlist_changes"]=all_changes[:20]
    result["portfolio_risk_notes"]=list(dict.fromkeys(all_risks))[:12]
    result["data_gaps"]=list(dict.fromkeys(all_gaps))[:12]
    for x in result.get("ranked_opportunities",[]):
        t=x.get("ticker")
        if t: ledger.setdefault("theses",{})[t]={"updated_at":now.isoformat(),"action":x.get("action"),
          "conviction":x.get("conviction"),"thesis":x.get("thesis"),"thesis_breakers":x.get("thesis_breakers",[])}
    ledger["last_run"]=now.isoformat(); ledger["universe_size"]=len(symbols)
    save("data/research_cache.json",cache); save("data/thesis_ledger.json",ledger)
    send_telegram(make_report(result))
    print(f"Finished: {len(symbols)} monitored; {len(companies)} deep researched; {len(result.get('ranked_opportunities',[]))} ideas")

if __name__=="__main__":
    try: main()
    except Exception: traceback.print_exc(); raise
