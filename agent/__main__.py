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
    
    # Compress research before sending it to the LLM.
    # Large SEC filing lists and news snippets can make requests exceed Groq's limits.
    def compact_company(company):
        snapshot = company.get("company_snapshot", {}) or {}
        sec = company.get("sec_filings_and_facts", {}) or {}

        return {
            "ticker": company.get("ticker"),
            "market_data": company.get("market_data", {}),
            "company_snapshot": {
                k: (str(v)[:1200] if isinstance(v, str) else v)
                for k, v in snapshot.items()
                if k != "business_summary"
            } | {
                "business_summary": str(
                    snapshot.get("business_summary", "")
                )[:1000]
            },
            "company_news": [
                {
                    "title": str(n.get("title", ""))[:250],
                    "source": n.get("source"),
                    "published": n.get("published"),
                    "url": n.get("url"),
                    "snippet": str(n.get("snippet", ""))[:180]
                }
                for n in (company.get("company_news", []) or [])[:5]
                if isinstance(n, dict)
            ],
            "sec_filings_and_facts": {
                "company": sec.get("company"),
                "filings": (sec.get("filings", []) or [])[:5],
                "annual_facts": {
                    k: (v or [])[:2]
                    for k, v in (sec.get("annual_facts", {}) or {}).items()
                },
                "coverage": sec.get("coverage"),
                "error": sec.get("error")
            },
            "research_error": company.get("research_error")
        }

    compact_companies = [compact_company(c) for c in companies]

    # Three companies per request. Global news is included only once
    # to avoid repeating the same large payload in every request.
    batch_size = 1
    batches = [
        compact_companies[i:i + batch_size]
        for i in range(0, len(compact_companies), batch_size)
    ]

    results = []

    for batch_number, batch in enumerate(batches, start=1):
        print(
            f"LLM analysis batch {batch_number}/{len(batches)} "
            f"with {len(batch)} companies"
        )

        llm_payload = {
            "generated_at": shared.get("generated_at"),
            "market_data_source": shared.get("market_data_source"),
            "universe_size": shared.get("universe_size"),
            "deep_research_count": len(compact_companies),
            "market_benchmarks": shared.get("market_benchmarks", {}),
            "global_news": (
                shared.get("global_news", [])[:12]
                if batch_number == 1 else []
            ),
            "prior_thesis_ledger": (
                shared.get("prior_thesis_ledger", {})
                if batch_number == 1 else {}
            ),
            "batch_number": batch_number,
            "batch_count": len(batches),
            "companies": batch
        }

        partial = call_llm(llm_payload)
        time.sleep(8)

        # Keep source identifiers and observed prices even if the model omits them.
        source_by_ticker = {c.get("ticker"): c for c in batch}
        for idea in partial.get("ranked_opportunities", []):
            ticker = str(idea.get("ticker", "")).upper()
            source = source_by_ticker.get(ticker, batch[0] if batch else {})
            snapshot = source.get("company_snapshot", {}) or {}
            idea.setdefault("ticker", source.get("ticker"))
            idea.setdefault("company", snapshot.get("longName") or snapshot.get("shortName") or source.get("ticker"))
            if idea.get("price") is None:
                idea["price"] = (source.get("market_data") or {}).get("price")

        results.append(partial)

    # Combine all LLM responses into one desk report.
    result = {
        "market_regime": results[0].get("market_regime", {}),
        "global_intelligence": [],
        "sector_views": [],
        "ranked_opportunities": [],
        "watchlist_changes": [],
        "portfolio_risk_notes": [],
        "data_gaps": []
    }

    for partial in results:
        result["global_intelligence"].extend(
            partial.get("global_intelligence", [])
        )
        result["sector_views"].extend(
            partial.get("sector_views", [])
        )
        result["ranked_opportunities"].extend(
            partial.get("ranked_opportunities", [])
        )
        result["watchlist_changes"].extend(
            partial.get("watchlist_changes", [])
        )
        result["portfolio_risk_notes"].extend(
            partial.get("portfolio_risk_notes", [])
        )
        result["data_gaps"].extend(
            partial.get("data_gaps", [])
        )

    # Rank opportunities by evidence conviction.
    # De-duplicate by ticker, keeping the strongest analysis.
    best_by_ticker = {}
    for idea in result["ranked_opportunities"]:
        ticker = str(idea.get("ticker", "")).upper()
        if not ticker:
            continue
        old = best_by_ticker.get(ticker)
        if old is None or int(idea.get("conviction") or 0) > int(old.get("conviction") or 0):
            best_by_ticker[ticker] = idea
    result["ranked_opportunities"] = list(best_by_ticker.values())
    result["ranked_opportunities"].sort(
        key=lambda x: int(x.get("conviction") or 0), reverse=True
    )
    result["ranked_opportunities"] = result["ranked_opportunities"][:8]
    result["sector_views"] = result["sector_views"][:8]
    result["global_intelligence"] = result["global_intelligence"][:10]
    result["watchlist_changes"] = result["watchlist_changes"][:20]
    result["portfolio_risk_notes"] = list(
        dict.fromkeys(result["portfolio_risk_notes"])
    )[:12]
    result["data_gaps"] = list(
        dict.fromkeys(result["data_gaps"])
    )[:12]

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
