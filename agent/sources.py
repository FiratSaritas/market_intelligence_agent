import os, json, time, math, requests
import yfinance as yf
from .universe import DEFAULT_UNIVERSE, BENCHMARKS

S=requests.Session()
S.headers.update({"User-Agent":os.getenv("SEC_USER_AGENT","Personal research research@example.com")})

def get_watchlist():
    raw=os.getenv("WATCHLIST","").strip()
    return list(dict.fromkeys(x.strip().upper() for x in raw.split(",") if x.strip()))[:250] if raw else DEFAULT_UNIVERSE

def _num(x):
    try:
        v=float(x)
        return v if math.isfinite(v) else None
    except Exception: return None

def fetch_market_data(tickers):
    symbols=list(dict.fromkeys(tickers+BENCHMARKS)); out={}
    try:
        df=yf.download(symbols,period="6mo",interval="1d",group_by="ticker",auto_adjust=True,progress=False,threads=True,timeout=30)
    except Exception as e: return {"assets":{},"error":str(e)}
    for sym in symbols:
        try:
            f=df[sym].dropna() if len(symbols)>1 else df.dropna()
            c=f["Close"].dropna(); v=f["Volume"].dropna()
            if len(c)<2: continue
            last=float(c.iloc[-1]); prev=float(c.iloc[-2]); avg=float(v.tail(20).mean()) if len(v)>=5 else 0
            out[sym]={"price":round(last,4),"as_of":str(c.index[-1]),
              "return_1d_pct":round((last/prev-1)*100,2) if prev else None,
              "return_5d_pct":round((last/float(c.iloc[-6])-1)*100,2) if len(c)>=6 else None,
              "return_1m_pct":round((last/float(c.iloc[-22])-1)*100,2) if len(c)>=22 else None,
              "return_3m_pct":round((last/float(c.iloc[-63])-1)*100,2) if len(c)>=63 else None,
              "volume_vs_20d":round(float(v.iloc[-1])/avg,2) if avg else None,
              "high_3m":round(float(c.tail(63).max()),4),"low_3m":round(float(c.tail(63).min()),4)}
        except Exception: pass
    return {"assets":out,"source":"Yahoo Finance via yfinance; coverage and delay vary"}

def fetch_company_snapshot(ticker):
    try:
        i=yf.Ticker(ticker).get_info() or {}
        keys=["longName","sector","industry","country","website","marketCap","enterpriseValue","trailingPE","forwardPE",
        "priceToSalesTrailing12Months","priceToBook","enterpriseToEbitda","profitMargins","operatingMargins","returnOnEquity",
        "revenueGrowth","earningsGrowth","freeCashflow","operatingCashflow","totalCash","totalDebt","debtToEquity","currentRatio",
        "recommendationKey","numberOfAnalystOpinions","targetMeanPrice","targetHighPrice","targetLowPrice","52WeekChange","beta",
        "sharesOutstanding","dividendYield"]
        d={k:i.get(k) for k in keys if i.get(k) is not None}
        d.update({"ticker":ticker,"business_summary":(i.get("longBusinessSummary") or "")[:2200],"quote_currency":i.get("currency")})
        return d
    except Exception as e: return {"ticker":ticker,"error":str(e)}

def gdelt(query,n=12):
    try:
        r=S.get("https://api.gdeltproject.org/api/v2/doc/doc",params={"query":query,"mode":"ArtList","format":"json","sort":"HybridRel","maxrecords":n,"timespan":"72h"},timeout=20)
        r.raise_for_status()
        return [{"title":a.get("title"),"url":a.get("url"),"source":a.get("domain"),"published":a.get("seendate"),"snippet":(a.get("snippet") or "")[:400]} for a in r.json().get("articles",[])]
    except Exception as e: return [{"error":str(e)}]

def fetch_global_news():
    qs=['"Federal Reserve" OR inflation OR rates OR tariffs OR sanctions',
        'geopolitics OR election OR conflict OR "defense spending" OR trade policy',
        '"artificial intelligence" OR semiconductor OR energy OR biotechnology OR cybersecurity',
        'oil OR natural gas OR copper OR gold OR supply chain OR shipping']
    items=[]
    for q in qs: items.extend(gdelt(q,10)); time.sleep(.4)
    seen=set(); result=[]
    for x in items:
        if x.get("url") and x["url"] not in seen: seen.add(x["url"]); result.append(x)
    return result[:35]

def fetch_company_news(ticker,name=""):
    return gdelt(f'"{ticker}" OR "{name}"',10)

def fetch_sec_data(ticker):
    try:
        path="data/sec_tickers.json"
        if os.path.exists(path): mapping=json.load(open(path))
        else:
            r=S.get("https://www.sec.gov/files/company_tickers.json",timeout=20); r.raise_for_status()
            mapping=r.json(); json.dump(mapping,open(path,"w"))
        match=next((v for v in mapping.values() if v.get("ticker","").upper()==ticker.upper()),None)
        if not match: return {"ticker":ticker,"coverage":"No direct SEC ticker mapping"}
        cik=str(match["cik_str"]).zfill(10)
        r=S.get(f"https://data.sec.gov/submissions/CIK{cik}.json",timeout=20); r.raise_for_status(); sub=r.json()
        recent=sub.get("filings",{}).get("recent",{}); filings=[]
        forms=recent.get("form",[]); dates=recent.get("filingDate",[]); docs=recent.get("primaryDocument",[]); accs=recent.get("accessionNumber",[])
        for n,form in enumerate(forms[:80]):
            if form in ("10-K","10-Q","8-K","20-F","6-K","S-1","DEF 14A","4"):
                acc=accs[n].replace("-","") if n<len(accs) else ""
                url=f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc}/{docs[n]}" if acc and n<len(docs) else None
                filings.append({"form":form,"date":dates[n] if n<len(dates) else None,"url":url})
            if len(filings)>=10: break
        r=S.get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json",timeout=25); r.raise_for_status()
        facts=r.json().get("facts",{}).get("us-gaap",{})
        tags={"Revenue":["RevenueFromContractWithCustomerExcludingAssessedTax","Revenues"],
        "OperatingIncome":["OperatingIncomeLoss"],"NetIncome":["NetIncomeLoss"],
        "OperatingCashFlow":["NetCashProvidedByUsedInOperatingActivities"],
        "Capex":["PaymentsToAcquirePropertyPlantAndEquipment"],"Cash":["CashAndCashEquivalentsAtCarryingValue"]}
        extracted={}
        for label,candidates in tags.items():
            for tag in candidates:
                if tag in facts:
                    units=facts[tag].get("units",{}); unit="USD" if "USD" in units else next(iter(units),None)
                    rows=units.get(unit,[]) if unit else []
                    rows=[x for x in rows if x.get("form") in ("10-K","20-F") and x.get("fp")=="FY" and x.get("val") is not None]
                    rows.sort(key=lambda x:x.get("end",""),reverse=True)
                    extracted[label]=[{"period_end":x.get("end"),"filed":x.get("filed"),"value":x.get("val"),"unit":unit} for x in rows[:4]]
                    break
        return {"ticker":ticker,"company":sub.get("name"),"cik":cik,"filings":filings,"annual_facts":extracted}
    except Exception as e: return {"ticker":ticker,"error":str(e),"coverage":"SEC data unavailable"}
