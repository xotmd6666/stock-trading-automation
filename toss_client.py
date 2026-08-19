"""토스증권 Open API 클라이언트.

공식 문서: https://developers.tossinvest.com/docs
스펙 소스: https://openapi.tossinvest.com/openapi-docs/latest/openapi.json

주의: 샌드박스/모의투자 환경이 없다. 이 클라이언트가 호출하는 모든 주문은 실계좌에 실제로 체결된다.
"""
import json
import time
from pathlib import Path

import requests

BASE_URL = "https://openapi.tossinvest.com"
SECRETS_DIR = Path(__file__).parent / "Secrets"
CREDENTIALS_PATH = SECRETS_DIR / "toss_credentials.json"
TOKEN_CACHE_PATH = SECRETS_DIR / ".token_cache.json"

# 토큰 만료 전 미리 재발급하기 위한 여유 시간(초)
TOKEN_REFRESH_MARGIN_SECONDS = 300


class TossApiError(Exception):
    def __init__(self, status_code, code, message, data=None):
        self.status_code = status_code
        self.code = code
        self.message = message
        self.data = data
        super().__init__(f"[{status_code} {code}] {message}" + (f" | {data}" if data else ""))


def _load_credentials():
    with open(CREDENTIALS_PATH, "r", encoding="utf-8") as f:
        creds = json.load(f)["toss_securities"]
    return creds["app_key"], creds["app_secret"]


class TossClient:
    def __init__(self):
        self.app_key, self.app_secret = _load_credentials()
        self._account_seq = None

    # ---------- 인증 ----------
    def _get_token(self):
        cached = self._read_token_cache()
        if cached and cached["expires_at"] - time.time() > TOKEN_REFRESH_MARGIN_SECONDS:
            return cached["access_token"]

        resp = requests.post(
            f"{BASE_URL}/oauth2/token",
            data={
                "grant_type": "client_credentials",
                "client_id": self.app_key,
                "client_secret": self.app_secret,
            },
            timeout=10,
        )
        if not resp.ok:
            body = self._safe_json(resp)
            raise TossApiError(resp.status_code, body.get("error", "unknown"), body.get("error_description", resp.text))

        body = resp.json()
        access_token = body["access_token"]
        expires_in = body.get("expires_in", 86400)
        self._write_token_cache(access_token, time.time() + expires_in)
        return access_token

    def _read_token_cache(self):
        if not TOKEN_CACHE_PATH.exists():
            return None
        try:
            with open(TOKEN_CACHE_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, OSError):
            return None

    def _write_token_cache(self, access_token, expires_at):
        with open(TOKEN_CACHE_PATH, "w", encoding="utf-8") as f:
            json.dump({"access_token": access_token, "expires_at": expires_at}, f)

    # ---------- 공통 요청 ----------
    @staticmethod
    def _safe_json(resp):
        try:
            return resp.json()
        except ValueError:
            return {}

    def _request(self, method, path, *, need_account=False, **kwargs):
        headers = kwargs.pop("headers", {})
        headers["Authorization"] = f"Bearer {self._get_token()}"
        if need_account:
            headers["X-Tossinvest-Account"] = str(self.get_account_seq())

        resp = requests.request(method, f"{BASE_URL}{path}", headers=headers, timeout=15, **kwargs)
        body = self._safe_json(resp)
        if not resp.ok:
            err = body.get("error", {})
            raise TossApiError(
                resp.status_code,
                err.get("code", "unknown"),
                err.get("message", resp.text),
                err.get("data"),
            )
        return body

    # ---------- 계좌 ----------
    def get_accounts(self):
        body = self._request("GET", "/api/v1/accounts")
        return body["result"]

    def get_account_seq(self):
        if self._account_seq is not None:
            return self._account_seq
        accounts = self.get_accounts()
        brokerage = next((a for a in accounts if a["accountType"] == "BROKERAGE"), None)
        if brokerage is None:
            raise RuntimeError(f"BROKERAGE 계좌를 찾을 수 없습니다. 조회된 계좌: {accounts}")
        self._account_seq = brokerage["accountSeq"]
        return self._account_seq

    # ---------- 보유 종목 ----------
    def get_holdings(self, symbol=None):
        params = {"symbol": symbol} if symbol else None
        body = self._request("GET", "/api/v1/holdings", need_account=True, params=params)
        return body["result"]

    # ---------- 시세 ----------
    def get_orderbook(self, symbol):
        body = self._request("GET", "/api/v1/orderbook", params={"symbol": symbol})
        return body["result"]

    # ---------- 주문 ----------
    def place_order(
        self,
        symbol,
        side,
        order_type,
        quantity=None,
        price=None,
        order_amount=None,
        time_in_force="DAY",
        client_order_id=None,
        confirm_high_value=False,
    ):
        if side not in ("BUY", "SELL"):
            raise ValueError("side must be BUY or SELL")
        if order_type not in ("LIMIT", "MARKET"):
            raise ValueError("order_type must be LIMIT or MARKET")
        if quantity is None and order_amount is None:
            raise ValueError("quantity 또는 order_amount 중 하나는 필수입니다")

        body = {
            "symbol": symbol,
            "side": side,
            "orderType": order_type,
            "timeInForce": time_in_force,
        }
        if quantity is not None:
            body["quantity"] = str(quantity)
        if order_amount is not None:
            body["orderAmount"] = str(order_amount)
        if price is not None:
            body["price"] = str(price)
        if client_order_id:
            body["clientOrderId"] = client_order_id
        if confirm_high_value:
            body["confirmHighValueOrder"] = True

        resp = self._request("POST", "/api/v1/orders", need_account=True, json=body)
        return resp["result"]

    def get_order(self, order_id):
        body = self._request("GET", f"/api/v1/orders/{order_id}", need_account=True)
        return body["result"]
