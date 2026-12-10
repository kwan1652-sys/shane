# 국내 주식 기업 분석기

기업명(또는 종목코드)을 입력하면 주가·차트·기술적 지표, 재무제표, 재무비율, 성장성, 뉴스를 한 화면에서 분석합니다.

## 설치 및 실행
```bash
pip install -r requirements.txt
streamlit run app.py
```
브라우저가 자동으로 열립니다 (http://localhost:8501).

## API 키 (모두 무료)
| 키 | 용도 | 발급처 |
|---|---|---|
| OpenDART 인증키 | 재무제표·재무비율·성장성 | https://opendart.fss.or.kr → 인증키 신청 |
| 네이버 Client ID/Secret | 뉴스 | https://developers.naver.com → 애플리케이션 등록 → '검색' API |
| Anthropic API 키 (선택) | 뉴스 AI 요약 (`pip install anthropic` 필요) | https://console.anthropic.com |

키는 실행 후 사이드바에 입력하거나, `.streamlit/secrets.toml.example`을 `secrets.toml`로 복사해 저장하면 매번 입력하지 않아도 됩니다.
주가·차트 기능은 키 없이 동작합니다.

## 구성
```
app.py                    화면(Streamlit)
data/market.py            종목 검색, 주가, 지수 (FinanceDataReader)
data/dart.py              OpenDART 재무제표 수집, 계정 추출, 캐시
data/news.py              네이버 뉴스 검색 API, AI 요약
analysis/technical.py     이동평균, RSI, MACD, 볼린저밴드, 골든/데드크로스, 수익률·변동성·MDD
analysis/fundamental.py   영업이익률, ROE, ROA, 부채비율, 유동비율, PER, PBR, CAGR
tests/test_offline.py     네트워크 없이 계산·화면 검증 (python -m pytest tests -q)
```

## 데이터 정확성 원칙
- 재무 수치는 금융감독원 DART 사업보고서 원문 계정에서 직접 계산합니다 (연결 우선, 없으면 별도).
- 모든 화면에 출처와 기준일을 표시합니다.
- ROE는 기말 자본 기준, PER/PBR은 현재가 ÷ 최근 사업연도 EPS/BPS 기준입니다.
- 뉴스의 긍정/부정 표시는 제목 키워드 기반 참고용입니다.

※ 본 프로그램은 정보 제공용이며 투자 권유가 아닙니다.
