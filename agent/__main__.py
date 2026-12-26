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
    # Rotate through the full universe in small batches so the job stays within
    # GitHub's execution limit and gradually covers every company.
    import concurrent.futures
    cursor=int(ledger.get("universe_cursor",0)) % max(1,len(symbols))
    batch_size=int(os.getenv("MAX_DEEP_RESEARCH","12"))
    deep=[symbols[(cursor+i)%len(symbols)] for i in range(min(batch_size,len(symbols)))]
    ledger["universe_cursor"]=(cursor+len(deep)) % max(1,len(symbols))
    global_news=fetch_global_news()
    today=now.date().isoformat()

    def research_one(t):
        item=cache.get(t,{})
        if item.get("research_date")!=today:
            snap=fetch_company_snapshot(t)
            name=snap.get("longName",t)
            item={"research_date":today,"snapshot":snap,
                  "news":fetch_company_news(t,name),"sec":fetch_sec_data(t)}
            cache[t]=item
        return {"ticker":t,"market_data":assets.get(t,{}),
                "company_snapshot":item.get("snapshot",{}),
                "company_news":item.get("news",[]),
                "sec_filings_and_facts":item.get("sec",{})}

    companies=[]
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        futures={pool.submit(research_one,t):t for t in deep}
        for future in concurrent.futures.as_completed(futures,timeout=300):
            ticker=futures[future]
            try:
                companies.append(future.result())
            except Exception as exc:
                print(f"Research skipped for {ticker}: {exc}")
                companies.append({"ticker":ticker,"market_data":assets.get(ticker,{}),
                                  "research_error":str(exc)})
    shared={"generated_at":now.isoformat(),"market_data_source":market.get("source"),
      "universe_size":len(symbols),"deep_research_count":len(companies),
      "market_benchmarks":{k:v for k,v in assets.items() if k in ["SPY","QQQ","IWM","DIA","GLD","TLT","UUP","CL=F","GC=F","^VIX"]},
      "global_news":global_news,"prior_thesis_ledger":ledger.get("theses",{})}
    result=call_llm({**shared,"companies":companies})
    if result.get("error"): raise RuntimeError(result["error"])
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
