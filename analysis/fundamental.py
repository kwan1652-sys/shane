"""재무비율·성장성 계산. 모든 값은 DART 원본 계정에서 직접 계산한다."""
from __future__ import annotations

import pandas as pd


def _ok(v) -> bool:
    return v is not None and not pd.isna(v)


def _first(*vals):
    """None/NaN이 아닌 첫 값 (연결 지배주주 항목이 없으면 전체 항목으로 대체)."""
    return next((v for v in vals if _ok(v)), None)


def _div(a, b):
    if a is None or b is None or pd.isna(a) or pd.isna(b) or b == 0:
        return None
    return a / b


def ratios(fs: pd.DataFrame) -> pd.DataFrame:
    """fs: 행=계정, 열=연도(오름차순). 반환: 행=비율, 열=연도. 단위는 %."""
    out = {}
    for y in fs.columns:
        g = lambda k: fs.at[k, y] if k in fs.index and _ok(fs.at[k, y]) else None
        equity = _first(g("지배주주지분"), g("자본총계"))
        ni = _first(g("지배주주순이익"), g("당기순이익"))
        # 평균자본 대신 기말자본 사용(단순화) - 화면에 명시한다
        r = {
            "영업이익률(%)": _pct(_div(g("영업이익"), g("매출액"))),
            "순이익률(%)": _pct(_div(ni, g("매출액"))),
            "ROE(%)": _pct(_div(ni, equity)),
            "ROA(%)": _pct(_div(g("당기순이익"), g("자산총계"))),
            "부채비율(%)": _pct(_div(g("부채총계"), g("자본총계"))),
            "유동비율(%)": _pct(_div(g("유동자산"), g("유동부채"))),
        }
        out[y] = r
    return pd.DataFrame(out)


def _pct(x):
    return None if x is None else x * 100


def growth(fs: pd.DataFrame) -> dict:
    """매출·영업이익·순이익의 전년 대비 증가율과 CAGR."""
    res = {}
    years = list(fs.columns)
    for item in ("매출액", "영업이익", "당기순이익"):
        if item not in fs.index:
            continue
        s = fs.loc[item].astype(float)
        yoy = {}
        for a, b in zip(years, years[1:]):
            # 기준값이 0 이하이면 증감률이 의미 없으므로 계산하지 않는다(적자 전환 등)
            yoy[b] = (s[b] / s[a] - 1) * 100 if pd.notna(s[a]) and pd.notna(s[b]) and s[a] > 0 else None
        cagr = None
        if len(years) >= 2:
            first, last, n = s[years[0]], s[years[-1]], len(years) - 1
            if pd.notna(first) and pd.notna(last) and first > 0 and last > 0:
                cagr = ((last / first) ** (1 / n) - 1) * 100
        res[item] = {"yoy": yoy, "cagr": cagr, "period": f"{years[0]}→{years[-1]}"}
    return res


def valuation(price: float, fs: pd.DataFrame, shares: float | None, year: int | None = None) -> dict:
    """PER/PBR/EPS/BPS. 최근 사업연도 재무와 현재 주가 기준. shares = 상장주식수."""
    if fs.empty:
        return {}
    y = year or fs.columns[-1]
    g = lambda k: fs.at[k, y] if k in fs.index and _ok(fs.at[k, y]) else None
    ni = _first(g("지배주주순이익"), g("당기순이익"))
    equity = _first(g("지배주주지분"), g("자본총계"))
    res = {"기준연도": y}
    if shares:
        eps, bps = _div(ni, shares), _div(equity, shares)
        res["EPS(원)"], res["BPS(원)"] = eps, bps
        res["PER(배)"] = _div(price, eps) if eps and eps > 0 else None
        res["PBR(배)"] = _div(price, bps) if bps and bps > 0 else None
    return res
