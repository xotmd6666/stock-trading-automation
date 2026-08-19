# Toss Securities 자동매매 (개인용)

토스증권 Open API로 실계좌 매수/매도를 실행하고, 체결 결과를 카카오톡 "나에게 보내기"로 알림받는 스크립트입니다.

## ⚠️ 먼저 읽어주세요

- **샌드박스/모의투자 환경이 없습니다.** 이 코드가 실행하는 모든 주문은 실계좌에 실제로 체결됩니다.
- `trade.py`에는 소액 안전장치가 있습니다 (`MAX_ORDER_USD = 50`, `MAX_ORDER_KRW = 70000`). 예상 주문 금액이 이 상한을 넘거나 계산이 안 되면 `--force` 없이는 실행을 거부합니다. 본인 계좌/리스크에 맞게 이 값을 직접 조정하세요.
- 각자 **본인 명의의 토스증권 계좌, 본인이 발급받은 API 키**로 사용해야 합니다. 이 저장소를 그대로 받아서 남의 키로 실행하는 게 아니라, 아래 "설정" 과정을 각자 진행해야 합니다.
- `Secrets/` 폴더(API 키, 토큰)는 `.gitignore`로 제외되어 있습니다. **절대 이 폴더 내용을 커밋/공유하지 마세요.**

## 준비물

1. Python 3.11+
2. 토스증권 계좌 + Open API 앱 (https://developers.tossinvest.com) — App Key/Secret 발급, **본인 PC의 공인 IP를 허용 목록에 등록**해야 API 호출이 됩니다.
3. (선택) 카카오톡 알림을 쓰려면 카카오 디벨로퍼스(https://developers.kakao.com) 에 앱을 만들고 "카카오 로그인" 활성화 + `talk_message` 동의항목 설정이 필요합니다.

## 설치

```bash
python -m venv .venv
.venv/Scripts/pip install -r requirements.txt   # macOS/Linux는 .venv/bin/pip
```

## 설정

1. `toss_credentials.example.json` → `Secrets/toss_credentials.json` 으로 복사 후 본인 App Key/Secret 입력
2. (카카오 알림 사용 시) `kakao_credentials.example.json` → `Secrets/kakao_credentials.json` 으로 복사 후 본인 REST API 키 입력, Redirect URI(`http://localhost:8899/oauth`)를 카카오 앱 콘솔에도 동일하게 등록
3. (카카오 알림 사용 시) 최초 1회만 아래 실행 — 브라우저가 열리면 로그인/동의:
   ```bash
   .venv/Scripts/python.exe kakao_auth_setup.py
   ```

## 사용법

```bash
# 미국 주식 시장가 매수 (수량 기준)
python trade.py --symbol AAPL --side BUY --order-type MARKET --qty 1

# 미국 주식 시장가 매수 (금액 기준, 달러)
python trade.py --symbol AAPL --side BUY --order-type MARKET --amount 10

# 국내 주식 지정가 매수
python trade.py --symbol 005930 --side BUY --order-type LIMIT --qty 1 --price 70000

# 매매 사유를 카카오톡 알림에 함께 남기기
python trade.py --symbol AAPL --side SELL --order-type MARKET --qty 0.5 --reason "손절 -5% 도달"

# 안전 상한을 넘는 주문을 의도적으로 실행
python trade.py --symbol AAPL --side BUY --order-type MARKET --amount 100 --force
```

카카오톡 자격증명(`Secrets/kakao_credentials.json`)이 없으면 매매 자체는 정상 진행되고, 알림 전송만 건너뜁니다.

## 구성

- `toss_client.py` — 토스증권 API 클라이언트 (토큰 발급/캐싱, 계좌·보유종목·호가 조회, 주문 생성/조회)
- `kakao_client.py` — 카카오톡 "나에게 보내기" 클라이언트 (토큰 자동 갱신)
- `kakao_auth_setup.py` — 카카오 최초 1회 인가용 스크립트
- `trade.py` — 매매 실행 CLI (안전장치 + 카카오 알림 포함)
