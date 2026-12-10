"""네이버 검색 API(공식)로 뉴스 수집. https://developers.naver.com 에서 무료 발급."""
from __future__ import annotations

import html
import re
from datetime import datetime
from email.utils import parsedate_to_datetime

import requests

URL = "https://openapi.naver.com/v1/search/news.json"

POS = ["상승", "급등", "호실적", "흑자", "최대", "수주", "증가", "개선", "신고가", "호조", "돌파", "확대", "상향"]
NEG = ["하락", "급락", "적자", "부진", "감소", "악화", "리콜", "소송", "하향", "우려", "손실", "횡령", "제재", "위기"]


def _clean(s: str) -> str:
    return html.unescape(re.sub(r"</?b>", "", s))


def fetch_news(client_id: str, client_secret: str, company: str, n: int = 30) -> list[dict]:
    r = requests.get(
        URL,
        headers={"X-Naver-Client-Id": client_id, "X-Naver-Client-Secret": client_secret},
        params={"query": company, "display": min(n, 100), "sort": "date"},
        timeout=15,
    )
    r.raise_for_status()
    items = []
    for it in r.json().get("items", []):
        title = _clean(it["title"])
        if company not in title and company not in _clean(it["description"]):
            continue  # 동명 키워드 노이즈 제거
        try:
            dt = parsedate_to_datetime(it["pubDate"]).replace(tzinfo=None)
        except Exception:
            dt = None
        items.append({
            "title": title,
            "desc": _clean(it["description"]),
            "link": it.get("originallink") or it["link"],
            "date": dt,
            "sentiment": keyword_sentiment(title),
        })
    return items


def keyword_sentiment(text: str) -> str:
    """단순 키워드 기반 참고용 분류. 정확한 판단은 AI 요약(Claude)을 쓰세요."""
    p, n = sum(w in text for w in POS), sum(w in text for w in NEG)
    return "긍정" if p > n else "부정" if n > p else "중립"


def ai_summary(api_key: str, company: str, items: list[dict], model: str = "claude-haiku-5-5") -> str:
    """(선택) Claude로 뉴스 요약. 제목·요약문만 전달한다."""
    import anthropic  # 선택 의존성

    body = "\n".join(f"- [{i['date']:%m/%d}] {i['title']}: {i['desc'][:120]}" for i in items[:20] if i["date"])
    msg = anthropic.Anthropic(api_key=api_key).messages.create(
        model=model, max_tokens=900,
        messages=[{"role": "user", "content":
            f"다음은 '{company}' 관련 최근 뉴스 목록입니다. 주요 이슈 3~5개를 요약하고, 호재/악재/중립으로 구분하세요. "
            f"목록에 없는 사실은 추가하지 마세요.\n\n{body}"}],
    )
    return msg.content[0].text
