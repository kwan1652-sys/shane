"""국내 주식 기업 분석기 - 실행: streamlit run app.py"""
from __future__ import annotations

import os
from datetime import date, timedelta

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from analysis import fundamental as fa
from analysis import technical as ta
from data import dart, market, news

st.set_page_config(page_title="국내 주식 기업 분석기", page_icon="📈", layout="wide")


# ---------------------------------------------------------------- 설정 / 키
def secret(name: str) -> str:
    try:
        v = st.secrets.get(name, "")
    except Exception:
        v = ""
    return v or os.environ.get(name, "")


with st.sidebar:
    st.header("⚙️ 설정")
    dart_key = st.text_input("OpenDART 인증키", value=secret("DART_API_KEY"), type="password",
                             help="재무제표·재무비율·성장성에 필요 (opendart.fss.or.kr 무료 발급)")
    naver_id = st.text_input("네이버 Client ID", value=secret("NAVER_CLIENT_ID"), type="password")
    naver_secret = st.text_input("네이버 Client Secret", value=secret("NAVER_CLIENT_SECRET"), type="password",
                                 help="뉴스 수집에 필요 (developers.naver.com 무료 발급)")
    claude_key = st.text_input("Anthropic API 키 (선택)", value=secret("ANTHROPIC_API_KEY"), type="password",
                               help="뉴스 AI 요약에 사용")
    period = st.selectbox("차트 기간", ["6개월", "1년", "3년", "5년"], index=1)
    fs_years = st.slider("재무 분석 연수", 3, 7, 5)
    st.caption("※ 본 프로그램은 정보 제공용 분석 도구이며 투자 권유가 아닙니다. 투자 판단과 책임은 이용자에게 있습니다.")


# ---------------------------------------------------------------- 캐시된 데이터 로더
@st.cache_data(ttl=3600, show_spinner=False)
def get_listing():
    return market.load_listing()


@st.cache_data(ttl=600, show_spinner=False)
def get_prices(code: str, start: str):
    return market.load_prices(code, start)


@st.cache_data(ttl=600, show_spinner=False)
def get_benchmark(symbol: str, start: str):
    return market.load_benchmark(start, symbol)


@st.cache_data(ttl=86400, show_spinner=False)
def get_fs(key: str, stock_code: str, n_years: int):
    cmap = dart.corp_code_map(key)
    if stock_code not in cmap:
        raise dart.DartError("DART 고유번호를 찾을 수 없습니다.")
    corp = cmap[stock_code]["corp_code"]
    # 사업보고서는 결산 후 3월 말 공시 → 4월 이후엔 전년도, 이전엔 전전년도가 최신
    today = date.today()
    last = today.year - 1 if today.month >= 4 else today.year - 2
    df = dart.multi_year(key, corp, list(range(last - n_years + 1, last + 1)))
    return df, df.attrs.get("basis", {}), corp


@st.cache_data(ttl=900, show_spinner=False)
def get_news(cid: str, csec: str, name: str):
    return news.fetch_news(cid, csec, name, 50)


def won(v, unit=1e8, suffix="억"):
    if v is None or pd.isna(v):
        return "-"
    return f"{v / unit:,.0f}{suffix}"


def pct(v, digits=1):
    return "-" if v is None or pd.isna(v) else f"{v:+.{digits}f}%"


# ---------------------------------------------------------------- 종목 선택
st.title("📈 국내 주식 기업 분석기")
query = st.text_input("기업명 또는 종목코드", placeholder="예: 삼성전자, 005930")
if not query:
    st.info("기업명 또는 6자리 종목코드를 입력하세요.")
    st.stop()

try:
    with st.spinner("종목 목록 조회 중..."):
        listing = get_listing()
except Exception as e:
    st.error(f"KRX 종목 목록을 불러오지 못했습니다: {e}")
    st.stop()

cands = market.find_company(listing, query)
if cands.empty:
    st.warning("일치하는 종목이 없습니다.")
    st.stop()
if len(cands) > 1:
    label = cands.apply(lambda r: f"{r['Name']} ({r['Code']}, {r['Market']})", axis=1).tolist()
    sel = st.selectbox("검색 결과", label, index=0)
    row = cands.iloc[label.index(sel)]
else:
    row = cands.iloc[0]

code, name, mkt = row["Code"], row["Name"], row["Market"]
shares = float(row["Stocks"]) if "Stocks" in row and pd.notna(row["Stocks"]) else None
st.subheader(f"{name}  ·  {code}  ·  {mkt}")

# ---------------------------------------------------------------- 주가 데이터
days = {"6개월": 183, "1년": 365, "3년": 365 * 3, "5년": 365 * 5}[period]
start = (date.today() - timedelta(days=days + 200)).isoformat()  # 120일선 계산 여유분
try:
    with st.spinner("주가 조회 중..."):
        px = ta.add_indicators(get_prices(code, start))
except Exception as e:
    st.error(f"주가를 불러오지 못했습니다: {e}")
    st.stop()
if len(px) < 30:
    st.error("주가 데이터가 부족합니다(신규 상장 등).")
    st.stop()

view = px[px.index >= pd.Timestamp(date.today() - timedelta(days=days))]
summ = ta.summarize(px)
last_dt = px.index[-1].date()

# 재무 (키가 있을 때)
fs, basis, fs_err = pd.DataFrame(), {}, None
if dart_key:
    try:
        with st.spinner("DART 재무제표 조회 중..."):
            fs, basis, _ = get_fs(dart_key, code, fs_years)
    except Exception as e:
        fs_err = str(e)

# ---------------------------------------------------------------- 탭
t_over, t_chart, t_fs, t_ratio, t_growth, t_news = st.tabs(
    ["🏠 개요", "📊 주가·차트", "📑 재무제표", "🧮 재무비율", "🚀 성장성", "📰 뉴스"])

with t_over:
    prev = px["Close"].iloc[-2]
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("현재가", f"{summ['last']:,.0f}원", f"{(summ['last'] / prev - 1) * 100:+.2f}%")
    c2.metric("시가총액", won(row.get("Marcap"), 1e12, "조") if row.get("Marcap", 0) >= 1e12 else won(row.get("Marcap")))
    c3.metric("52주 최고 / 최저", f"{summ['high52']:,.0f} / {summ['low52']:,.0f}")
    c4.metric("52주 고점 대비", pct(summ["from_high52"] * 100))
    val = fa.valuation(summ["last"], fs, shares) if not fs.empty else {}
    c5, c6, c7, c8 = st.columns(4)
    c5.metric("PER", f"{val['PER(배)']:.1f}배" if val.get("PER(배)") else "-")
    c6.metric("PBR", f"{val['PBR(배)']:.2f}배" if val.get("PBR(배)") else "-")
    if not fs.empty:
        rt = fa.ratios(fs)
        c7.metric("ROE", pct(rt.iloc[:, -1].get("ROE(%)")).lstrip("+"))
        c8.metric("부채비율", pct(rt.iloc[:, -1].get("부채비율(%)"), 0).lstrip("+"))
    st.caption(f"주가 기준일 {last_dt} · 출처: KRX/네이버(FinanceDataReader)"
               + (f" · PER/PBR: 현재가 ÷ {val.get('기준연도')}년 사업보고서 기준 EPS/BPS(지배주주)" if val else ""))
    st.markdown("#### 기술적 상태 요약")
    for s in ta.trend_comment(px):
        st.markdown(f"- {s}")
    if not dart_key:
        st.info("사이드바에 OpenDART 인증키를 입력하면 재무제표·재무비율·성장성 분석이 활성화됩니다.")
    elif fs_err:
        st.error(f"재무제표 조회 오류: {fs_err}")

with t_chart:
    show = st.multiselect("보조지표", ["MA5", "MA20", "MA60", "MA120", "볼린저밴드"], default=["MA20", "MA60", "MA120"])
    fig = make_subplots(rows=4, cols=1, shared_xaxes=True, vertical_spacing=0.02,
                        row_heights=[0.55, 0.15, 0.15, 0.15])
    fig.add_trace(go.Candlestick(x=view.index, open=view["Open"], high=view["High"], low=view["Low"],
                                 close=view["Close"], name="주가", increasing_line_color="#d62728",
                                 decreasing_line_color="#1f77b4"), row=1, col=1)
    for m in [s for s in show if s.startswith("MA")]:
        fig.add_trace(go.Scatter(x=view.index, y=view[m], name=m, line=dict(width=1.2)), row=1, col=1)
    if "볼린저밴드" in show:
        for k in ("BB_UP", "BB_LOW"):
            fig.add_trace(go.Scatter(x=view.index, y=view[k], name=k, line=dict(width=1, dash="dot", color="gray")), row=1, col=1)
    sig = ta.cross_signals(view)
    g, d = view[sig["golden"]], view[sig["dead"]]
    fig.add_trace(go.Scatter(x=g.index, y=g["Low"] * 0.97, mode="markers", name="골든크로스(20/60)",
                             marker=dict(symbol="triangle-up", size=12, color="red")), row=1, col=1)
    fig.add_trace(go.Scatter(x=d.index, y=d["High"] * 1.03, mode="markers", name="데드크로스(20/60)",
                             marker=dict(symbol="triangle-down", size=12, color="blue")), row=1, col=1)
    colors = ["#d62728" if c >= o else "#1f77b4" for c, o in zip(view["Close"], view["Open"])]
    fig.add_trace(go.Bar(x=view.index, y=view["Volume"], name="거래량", marker_color=colors, showlegend=False), row=2, col=1)
    fig.add_trace(go.Scatter(x=view.index, y=view["RSI"], name="RSI", line=dict(color="purple")), row=3, col=1)
    fig.add_hline(y=70, line_dash="dash", line_color="red", row=3, col=1)
    fig.add_hline(y=30, line_dash="dash", line_color="blue", row=3, col=1)
    fig.add_trace(go.Bar(x=view.index, y=view["MACD_HIST"], name="MACD Hist", marker_color="gray", showlegend=False), row=4, col=1)
    fig.add_trace(go.Scatter(x=view.index, y=view["MACD"], name="MACD", line=dict(width=1.2)), row=4, col=1)
    fig.add_trace(go.Scatter(x=view.index, y=view["MACD_SIGNAL"], name="Signal", line=dict(width=1.2)), row=4, col=1)
    fig.update_layout(height=850, xaxis_rangeslider_visible=False, margin=dict(t=20, b=20),
                      legend=dict(orientation="h", y=1.02))
    fig.update_xaxes(rangebreaks=[dict(bounds=["sat", "mon"])])
    for i, t in enumerate(["가격", "거래량", "RSI(14)", "MACD"], 1):
        fig.update_yaxes(title_text=t, row=i, col=1)
    st.plotly_chart(fig, use_container_width=True)

    st.markdown("#### 수익률 · 위험")
    c = st.columns(6)
    for col, (lbl, k) in zip(c, [("1개월", "ret_1M"), ("3개월", "ret_3M"), ("6개월", "ret_6M"), ("1년", "ret_1Y")]):
        col.metric(lbl, pct(summ[k] * 100 if summ[k] is not None else None))
    c[4].metric("연환산 변동성", f"{summ['vol_annual'] * 100:.1f}%" if summ["vol_annual"] else "-")
    c[5].metric("1년 최대낙폭(MDD)", f"{summ['mdd'] * 100:.1f}%")

    bsym = "KQ11" if "KOSDAQ" in str(mkt).upper() else "KS11"
    try:
        bm = get_benchmark(bsym, view.index[0].date().isoformat())
        comp = pd.concat({name: view["Close"], "KOSDAQ" if bsym == "KQ11" else "KOSPI": bm}, axis=1).dropna()
        comp = comp / comp.iloc[0] * 100
        st.markdown(f"#### 지수 대비 상대 수익률 (시작=100)")
        st.line_chart(comp)
    except Exception as e:
        st.caption(f"지수 비교 데이터를 불러오지 못했습니다: {e}")

def need_fs():
    if not dart_key:
        st.info("사이드바에 OpenDART 인증키를 입력하세요.")
        return True
    if fs_err:
        st.error(f"재무제표 조회 오류: {fs_err}")
        return True
    if fs.empty:
        st.warning("DART에 공시된 사업보고서 재무제표가 없습니다.")
        return True
    return False

with t_fs:
    if not need_fs():
        unit = st.radio("단위", ["억원", "조원"], horizontal=True)
        div = 1e8 if unit == "억원" else 1e12
        show_fs = fs.copy()
        money = [i for i in show_fs.index if i != "EPS"]
        show_fs.loc[money] = show_fs.loc[money].astype(float) / div
        show_fs.columns = [f"{y} ({basis.get(y, '')})" for y in show_fs.columns]
        st.dataframe(show_fs.style.format("{:,.2f}" if unit == "조원" else "{:,.0f}", na_rep="-"), use_container_width=True)
        st.caption(f"출처: 금융감독원 OpenDART 사업보고서(연간) · 단위: {unit} (EPS는 원) · 연결 우선, 없으면 별도")
        plot = fs.loc[[i for i in ("매출액", "영업이익", "당기순이익") if i in fs.index]].T / 1e8
        fig = go.Figure([go.Bar(x=plot.index.astype(str), y=plot[c], name=c) for c in plot.columns])
        fig.update_layout(barmode="group", height=380, yaxis_title="억원", margin=dict(t=20))
        st.plotly_chart(fig, use_container_width=True)

with t_ratio:
    if not need_fs():
        rt = fa.ratios(fs)
        st.dataframe(rt.style.format("{:,.1f}", na_rep="-"), use_container_width=True)
        st.caption("ROE = 지배주주순이익 ÷ 기말 지배주주지분 (평균자본이 아닌 기말 기준). 부채비율 = 부채총계 ÷ 자본총계.")
        pick = st.multiselect("추이 그래프", list(rt.index), default=["영업이익률(%)", "ROE(%)"])
        if pick:
            st.line_chart(rt.loc[pick].T.astype(float))
        val = fa.valuation(summ["last"], fs, shares)
        if val:
            st.markdown("#### 밸류에이션 (현재가 기준)")
            v = st.columns(4)
            v[0].metric("EPS", f"{val['EPS(원)']:,.0f}원" if val.get("EPS(원)") else "-")
            v[1].metric("BPS", f"{val['BPS(원)']:,.0f}원" if val.get("BPS(원)") else "-")
            v[2].metric("PER", f"{val['PER(배)']:.1f}배" if val.get("PER(배)") else "-")
            v[3].metric("PBR", f"{val['PBR(배)']:.2f}배" if val.get("PBR(배)") else "-")
            st.caption(f"EPS·BPS = {val['기준연도']}년 지배주주 이익·자본 ÷ 현재 상장주식수(보통주+우선주 구분 없이 KRX 상장주식수). 적자 시 PER 미표시.")

with t_growth:
    if not need_fs():
        gr = fa.growth(fs)
        cols = st.columns(len(gr))
        for col, (item, g) in zip(cols, gr.items()):
            col.metric(f"{item} CAGR ({g['period']})", pct(g["cagr"]))
        yoy = pd.DataFrame({k: v["yoy"] for k, v in gr.items()}).T
        st.markdown("#### 전년 대비 증가율 (%)")
        st.dataframe(yoy.style.format("{:+.1f}", na_rep="-"), use_container_width=True)
        st.caption("기준 연도 값이 0 이하(적자)인 경우 증가율·CAGR은 의미가 없어 표시하지 않습니다.")
        if "EPS" in fs.index:
            st.markdown("#### EPS 추이 (원)")
            st.bar_chart(fs.loc["EPS"].astype(float))

with t_news:
    if not (naver_id and naver_secret):
        st.info("사이드바에 네이버 검색 API Client ID / Secret을 입력하세요.")
    else:
        try:
            items = get_news(naver_id, naver_secret, name)
        except Exception as e:
            items = None
            st.error(f"뉴스 조회 오류: {e}")
        if items is not None:
            if not items:
                st.warning("관련 뉴스가 없습니다.")
            else:
                cnt = pd.Series([i["sentiment"] for i in items]).value_counts()
                c = st.columns(3)
                for col, k in zip(c, ["긍정", "중립", "부정"]):
                    col.metric(f"{k} (키워드 기준)", int(cnt.get(k, 0)))
                if claude_key and st.button("🤖 AI 뉴스 요약 생성"):
                    try:
                        with st.spinner("요약 중..."):
                            st.markdown(news.ai_summary(claude_key, name, items))
                    except Exception as e:
                        st.error(f"AI 요약 오류: {e}")
                icon = {"긍정": "🔴", "부정": "🔵", "중립": "⚪"}
                for i in items:
                    dt = i["date"].strftime("%Y-%m-%d %H:%M") if i["date"] else ""
                    st.markdown(f"{icon[i['sentiment']]} **[{i['title']}]({i['link']})**  \n"
                                f"<span style='color:gray;font-size:0.85em'>{dt} · {i['desc'][:150]}</span>",
                                unsafe_allow_html=True)
                st.caption("출처: 네이버 검색 API · 긍정/부정은 제목 키워드 기반 참고용 분류입니다.")
