"""종목 검색 및 주가 데이터 (FinanceDataReader 사용)."""
from __future__ import annotations

import pandas as pd
import FinanceDataReader as fdr


def load_listing() -> pd.DataFrame:
    """KRX 상장 종목 목록. 컬럼: Code, Name, Market, Marcap 등."""
    df = fdr.StockListing("KRX")
    return df[["Code", "Name", "Market"] + [c for c in ("Marcap", "Stocks") if c in df.columns]]


def find_company(listing: pd.DataFrame, query: str, limit: int = 10) -> pd.DataFrame:
    """기업명(부분 일치) 또는 6자리 종목코드로 검색. 정확히 일치하는 이름을 먼저 보여준다."""
    q = query.strip()
    if not q:
        return listing.iloc[0:0]
    if q.isdigit():
        return listing[listing["Code"] == q.zfill(6)].head(limit)
    exact = listing[listing["Name"] == q]
    part = listing[listing["Name"].str.contains(q, case=False, na=False, regex=False)]
    out = pd.concat([exact, part]).drop_duplicates("Code")
    if "Marcap" in out.columns:
        out = pd.concat([out.head(len(exact)), out.iloc[len(exact):].sort_values("Marcap", ascending=False)])
    return out.head(limit)


def load_prices(code: str, start: str, end: str | None = None) -> pd.DataFrame:
    df = fdr.DataReader(code, start, end)
    return df[["Open", "High", "Low", "Close", "Volume"]].dropna()


def load_benchmark(start: str, symbol: str = "KS11") -> pd.Series:
    """KOSPI(KS11) / KOSDAQ(KQ11) 종가."""
    return fdr.DataReader(symbol, start)["Close"]
