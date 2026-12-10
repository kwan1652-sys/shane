"""기술적 지표 및 주가 통계 (순수 pandas, 외부 지표 라이브러리 불필요)."""
from __future__ import annotations

import numpy as np
import pandas as pd


def add_indicators(df: pd.DataFrame) -> pd.DataFrame:
    d = df.copy()
    c = d["Close"]
    for n in (5, 20, 60, 120):
        d[f"MA{n}"] = c.rolling(n).mean()

    # RSI(14) - Wilder 평활
    delta = c.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
    rs = gain / loss.replace(0, np.nan)
    d["RSI"] = (100 - 100 / (1 + rs)).where(loss != 0, 100.0)

    # MACD(12,26,9)
    ema12, ema26 = c.ewm(span=12, adjust=False).mean(), c.ewm(span=26, adjust=False).mean()
    d["MACD"] = ema12 - ema26
    d["MACD_SIGNAL"] = d["MACD"].ewm(span=9, adjust=False).mean()
    d["MACD_HIST"] = d["MACD"] - d["MACD_SIGNAL"]

    # 볼린저밴드(20, 2σ)
    mid, std = c.rolling(20).mean(), c.rolling(20).std()
    d["BB_MID"], d["BB_UP"], d["BB_LOW"] = mid, mid + 2 * std, mid - 2 * std
    return d


def cross_signals(d: pd.DataFrame, fast: str = "MA20", slow: str = "MA60") -> pd.DataFrame:
    """골든크로스(fast가 slow를 상향 돌파) / 데드크로스(하향 돌파) 발생일."""
    diff = d[fast] - d[slow]
    prev = diff.shift(1)
    golden = (prev <= 0) & (diff > 0)
    dead = (prev >= 0) & (diff < 0)
    out = pd.DataFrame({"golden": golden, "dead": dead}, index=d.index)
    return out


def summarize(d: pd.DataFrame) -> dict:
    """최신 시점 기준 요약 통계."""
    c = d["Close"]
    last = c.iloc[-1]
    year = d.tail(252)
    ret = c.pct_change().dropna()
    res = {
        "last": float(last),
        "high52": float(year["High"].max()),
        "low52": float(year["Low"].min()),
        "vol_annual": float(ret.tail(252).std() * np.sqrt(252)) if len(ret) > 20 else None,
        "rsi": float(d["RSI"].iloc[-1]),
    }
    res["from_high52"] = last / res["high52"] - 1
    for label, n in (("1M", 21), ("3M", 63), ("6M", 126), ("1Y", 252)):
        res[f"ret_{label}"] = float(last / c.iloc[-n - 1] - 1) if len(c) > n else None
    # 최대낙폭(MDD, 최근 1년)
    peak = year["Close"].cummax()
    res["mdd"] = float((year["Close"] / peak - 1).min())
    return res


def trend_comment(d: pd.DataFrame) -> list[str]:
    """지표 상태를 사실 서술형 문장으로 요약 (투자 권유 아님)."""
    r = d.iloc[-1]
    out = []
    if pd.notna(r["MA120"]):
        if r["MA5"] > r["MA20"] > r["MA60"] > r["MA120"]:
            out.append("이동평균선이 정배열(5>20>60>120)입니다.")
        elif r["MA5"] < r["MA20"] < r["MA60"] < r["MA120"]:
            out.append("이동평균선이 역배열(5<20<60<120)입니다.")
        else:
            out.append("이동평균선이 혼조(정·역배열 아님) 상태입니다.")
    rsi = r["RSI"]
    if rsi >= 70:
        out.append(f"RSI {rsi:.1f}: 과매수 구간(70 이상)입니다.")
    elif rsi <= 30:
        out.append(f"RSI {rsi:.1f}: 과매도 구간(30 이하)입니다.")
    else:
        out.append(f"RSI {rsi:.1f}: 중립 구간입니다.")
    out.append("MACD가 시그널선 " + ("위(상승 모멘텀)" if r["MACD"] > r["MACD_SIGNAL"] else "아래(하락 모멘텀)") + "에 있습니다.")
    if pd.notna(r["BB_UP"]):
        if r["Close"] > r["BB_UP"]:
            out.append("종가가 볼린저밴드 상단 위에 있습니다.")
        elif r["Close"] < r["BB_LOW"]:
            out.append("종가가 볼린저밴드 하단 아래에 있습니다.")
    return out
