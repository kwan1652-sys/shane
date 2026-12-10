"""OpenDART(금융감독원 전자공시) 재무제표 수집.

필요: OpenDART 인증키 (https://opendart.fss.or.kr, 무료)
"""
from __future__ import annotations

import io
import json
import time
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

import pandas as pd
import requests

BASE = "https://opendart.fss.or.kr/api"
CACHE = Path(__file__).resolve().parent.parent / "cache"
CACHE.mkdir(exist_ok=True)

REPORT_CODES = {"annual": "11011", "q1": "11013", "half": "11012", "q3": "11014"}


class DartError(Exception):
    pass


def _get(path: str, key: str, **params) -> requests.Response:
    r = requests.get(f"{BASE}/{path}", params={"crtfc_key": key, **params}, timeout=30)
    r.raise_for_status()
    return r


def corp_code_map(key: str) -> dict[str, dict]:
    """종목코드(6자리) -> {corp_code, corp_name}. 하루 한 번만 내려받아 캐시."""
    f = CACHE / "corp_codes.json"
    if f.exists() and time.time() - f.stat().st_mtime < 86400:
        return json.loads(f.read_text(encoding="utf-8"))
    r = _get("corpCode.xml", key)
    try:
        z = zipfile.ZipFile(io.BytesIO(r.content))
    except zipfile.BadZipFile:  # 키 오류 시 XML 에러 메시지가 온다
        raise DartError(f"corpCode 다운로드 실패: {r.text[:200]}")
    root = ET.fromstring(z.read(z.namelist()[0]))
    out = {}
    for it in root.iter("list"):
        sc = (it.findtext("stock_code") or "").strip()
        if sc:
            out[sc] = {"corp_code": it.findtext("corp_code"), "corp_name": it.findtext("corp_name")}
    f.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    return out


def _num(s) -> float | None:
    if s is None:
        return None
    s = str(s).replace(",", "").strip()
    if s in ("", "-"):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def fetch_statement(key: str, corp_code: str, year: int, report: str = "annual") -> pd.DataFrame:
    """단일회계연도 전체 재무제표. 연결(CFS) 우선, 없으면 별도(OFS)."""
    for fs_div in ("CFS", "OFS"):
        j = _get("fnlttSinglAcntAll.json", key, corp_code=corp_code, bsns_year=str(year),
                 reprt_code=REPORT_CODES[report], fs_div=fs_div).json()
        if j.get("status") == "000":
            df = pd.DataFrame(j["list"])
            df["fs_div"] = fs_div
            return df
        if j.get("status") not in ("013",):  # 013 = 조회 데이터 없음
            raise DartError(f"DART {j.get('status')}: {j.get('message')}")
    return pd.DataFrame()


# 계정과목 -> (재무제표 구분, 후보 계정ID 목록, 후보 계정명 목록)
ACCOUNTS = {
    "매출액": ("IS", ["ifrs-full_Revenue", "ifrs_Revenue"], ["매출액", "수익(매출액)", "영업수익"]),
    "영업이익": ("IS", ["dart_OperatingIncomeLoss"], ["영업이익", "영업이익(손실)"]),
    "당기순이익": ("IS", ["ifrs-full_ProfitLoss", "ifrs_ProfitLoss"], ["당기순이익", "당기순이익(손실)", "연결당기순이익"]),
    "지배주주순이익": ("IS", ["ifrs-full_ProfitLossAttributableToOwnersOfParent"], ["지배기업 소유주지분", "지배기업의 소유주에게 귀속되는 당기순이익"]),
    "EPS": ("IS", ["ifrs-full_BasicEarningsLossPerShare"], ["기본주당이익", "기본주당이익(손실)", "기본주당순이익"]),
    "자산총계": ("BS", ["ifrs-full_Assets"], ["자산총계"]),
    "부채총계": ("BS", ["ifrs-full_Liabilities"], ["부채총계"]),
    "자본총계": ("BS", ["ifrs-full_Equity"], ["자본총계"]),
    "지배주주지분": ("BS", ["ifrs-full_EquityAttributableToOwnersOfParent"], ["지배기업 소유주지분", "지배기업의 소유주에게 귀속되는 자본"]),
    "유동자산": ("BS", ["ifrs-full_CurrentAssets"], ["유동자산"]),
    "유동부채": ("BS", ["ifrs-full_CurrentLiabilities"], ["유동부채"]),
    "영업활동현금흐름": ("CF", ["ifrs-full_CashFlowsFromUsedInOperatingActivities"], ["영업활동현금흐름", "영업활동 현금흐름"]),
}


def extract_accounts(df: pd.DataFrame) -> dict[str, float | None]:
    """원본 계정 목록에서 핵심 항목의 '당기' 금액을 뽑는다. 손익은 IS/CIS 둘 다 탐색."""
    res = {}
    if df.empty:
        return {k: None for k in ACCOUNTS}
    for name, (sj, ids, names) in ACCOUNTS.items():
        sub = df[df["sj_div"].isin([sj, "CIS"] if sj == "IS" else [sj])]
        hit = sub[sub["account_id"].isin(ids)]
        if hit.empty:
            hit = sub[sub["account_nm"].str.strip().isin(names)]
        res[name] = _num(hit.iloc[0]["thstrm_amount"]) if not hit.empty else None
    return res


def multi_year(key: str, corp_code: str, years: list[int]) -> pd.DataFrame:
    """연도별 핵심 계정표 (행=계정, 열=연도). 캐시 사용."""
    cols, basis = {}, {}
    for y in years:
        cf = CACHE / f"fs_{corp_code}_{y}.json"
        if cf.exists():
            acc = json.loads(cf.read_text(encoding="utf-8"))
        else:
            raw = fetch_statement(key, corp_code, y)
            if raw.empty:
                continue
            acc = extract_accounts(raw)
            acc["_basis"] = "연결" if raw["fs_div"].iloc[0] == "CFS" else "별도"
            cf.write_text(json.dumps(acc, ensure_ascii=False), encoding="utf-8")
        basis[y] = acc.pop("_basis", "")
        cols[y] = acc
    df = pd.DataFrame(cols)
    df.attrs["basis"] = basis
    return df
