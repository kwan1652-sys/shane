"""네트워크 없이 계산 로직과 앱 화면을 검증하는 테스트. 실행: python -m pytest tests -q"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from analysis import fundamental as fa, technical as ta
from data import dart, market, news


def fake_prices(n=600, seed=0):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range(end=pd.Timestamp.today().normalize(), periods=n)
    close = 50000 * np.exp(np.cumsum(rng.normal(0.0005, 0.015, n)))
    return pd.DataFrame({"Open": close * 0.995, "High": close * 1.01, "Low": close * 0.99,
                         "Close": close, "Volume": rng.integers(1e5, 1e6, n)}, index=idx)


def fake_fs():
    yrs = [2021, 2022, 2023, 2024, 2025]
    return pd.DataFrame({
        y: {"매출액": 100e9 * 1.1 ** i, "영업이익": 10e9 * 1.2 ** i, "당기순이익": 8e9 * 1.2 ** i,
            "지배주주순이익": 7e9 * 1.2 ** i, "EPS": 700 * 1.2 ** i, "자산총계": 200e9, "부채총계": 80e9,
            "자본총계": 120e9, "지배주주지분": np.nan if i == 4 else 100e9, "유동자산": 60e9,
            "유동부채": 40e9, "영업활동현금흐름": 12e9} for i, y in enumerate(yrs)})


def test_rsi_bounds_and_known_values():
    d = ta.add_indicators(fake_prices())
    assert d["RSI"].dropna().between(0, 100).all()
    up = pd.DataFrame({k: np.arange(1, 101, dtype=float) for k in ("Open", "High", "Low", "Close")} | {"Volume": 1})
    assert ta.add_indicators(up)["RSI"].iloc[-1] == 100.0          # 계속 상승 → RSI 100
    assert abs(ta.add_indicators(up)["MA5"].iloc[-1] - 98) < 1e-9   # (96..100)/5


def test_cross_signal():
    d = pd.DataFrame({"MA20": [1, 1, 3, 3, 0], "MA60": [2, 2, 2, 2, 2]})
    s = ta.cross_signals(d)
    assert s["golden"].tolist() == [False, False, True, False, False]
    assert s["dead"].tolist() == [False, False, False, False, True]


def test_summary():
    s = ta.summarize(ta.add_indicators(fake_prices()))
    assert s["low52"] <= s["last"] <= s["high52"] and s["mdd"] <= 0
    assert ta.trend_comment(ta.add_indicators(fake_prices()))


def test_ratios_growth_valuation():
    fs = fake_fs()
    r = fa.ratios(fs)
    assert abs(r.at["영업이익률(%)", 2021] - 10) < 1e-9
    assert abs(r.at["부채비율(%)", 2021] - 80 / 120 * 100) < 1e-9
    assert abs(r.at["ROE(%)", 2021] - 7.0) < 1e-9                  # 7/100
    assert abs(r.at["ROE(%)", 2025] - 7e9 * 1.2**4 / 120e9 * 100) < 1e-9  # 지배지분 NaN → 자본총계로 대체
    g = fa.growth(fs)
    assert abs(g["매출액"]["cagr"] - 10) < 1e-9
    assert abs(g["영업이익"]["yoy"][2022] - 20) < 1e-9
    v = fa.valuation(10000, fs, shares=10e6, year=2024)
    assert abs(v["EPS(원)"] - 7e9 * 1.2**3 / 10e6) < 1e-6
    assert abs(v["PBR(배)"] - 10000 / (100e9 / 10e6)) < 1e-9


def test_growth_skips_negative_base():
    fs = pd.DataFrame({2023: {"매출액": 10, "영업이익": -5, "당기순이익": -1},
                       2024: {"매출액": 12, "영업이익": 3, "당기순이익": 2}})
    g = fa.growth(fs)
    assert g["영업이익"]["yoy"][2024] is None and g["영업이익"]["cagr"] is None


def test_dart_extract():
    raw = pd.DataFrame([
        {"sj_div": "BS", "account_id": "ifrs-full_Assets", "account_nm": "자산총계", "thstrm_amount": "1,000"},
        {"sj_div": "CIS", "account_id": "ifrs-full_Revenue", "account_nm": "매출액", "thstrm_amount": "500"},
        {"sj_div": "IS", "account_id": "-표준계정코드 미사용-", "account_nm": "영업이익", "thstrm_amount": "50"},
        {"sj_div": "BS", "account_id": "ifrs-full_Liabilities", "account_nm": "부채총계", "thstrm_amount": "-"},
    ])
    a = dart.extract_accounts(raw)
    assert a["자산총계"] == 1000 and a["매출액"] == 500 and a["영업이익"] == 50   # 계정명 대체 매칭
    assert a["부채총계"] is None and a["자본총계"] is None


def test_search_and_news_helpers():
    lst = pd.DataFrame({"Code": ["005930", "005935", "000660"], "Name": ["삼성전자", "삼성전자우", "SK하이닉스"],
                        "Market": ["KOSPI"] * 3, "Marcap": [3, 1, 2], "Stocks": [1, 1, 1]})
    assert market.find_company(lst, "삼성전자")["Code"].iloc[0] == "005930"
    assert market.find_company(lst, "5930")["Code"].tolist() == ["005930"]
    assert news._clean("<b>삼성</b> &amp; 뉴스") == "삼성 & 뉴스"
    assert news.keyword_sentiment("영업이익 급등, 최대 실적") == "긍정"


def test_app_renders_with_mocks(monkeypatch):
    from streamlit.testing.v1 import AppTest
    lst = pd.DataFrame({"Code": ["005930"], "Name": ["테스트전자"], "Market": ["KOSPI"],
                        "Marcap": [500e12], "Stocks": [5.9e9]})
    monkeypatch.setattr(market, "load_listing", lambda: lst)
    monkeypatch.setattr(market, "load_prices", lambda code, start, end=None: fake_prices())
    monkeypatch.setattr(market, "load_benchmark", lambda start, sym="KS11": fake_prices(seed=1)["Close"])
    monkeypatch.setattr(dart, "corp_code_map", lambda key: {"005930": {"corp_code": "00126380", "corp_name": "x"}})
    fs = fake_fs(); fs.attrs["basis"] = {y: "연결" for y in fs.columns}
    monkeypatch.setattr(dart, "multi_year", lambda key, corp, years: fs)
    items = [{"title": "테스트전자 호실적", "desc": "설명", "link": "https://example.com",
              "date": pd.Timestamp("2026-12-01"), "sentiment": "긍정"}]
    monkeypatch.setattr(news, "fetch_news", lambda *a, **k: items)
    monkeypatch.setenv("DART_API_KEY", "dummy"); monkeypatch.setenv("NAVER_CLIENT_ID", "dummy")
    monkeypatch.setenv("NAVER_CLIENT_SECRET", "dummy")

    at = AppTest.from_file(str(Path(__file__).resolve().parent.parent / "app.py"), default_timeout=60)
    at.run()
    at.text_input[0].set_value("테스트전자").run()
    assert not at.exception, at.exception
    assert not at.error, [e.value for e in at.error]
    labels = [m.label for m in at.metric]
    for k in ("현재가", "PER", "PBR", "ROE", "매출액 CAGR (2021→2025)"):
        assert k in labels, labels
    assert len(at.dataframe) >= 3
