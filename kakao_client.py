"""카카오톡 "나에게 보내기" 알림 클라이언트.

공식 문서: https://developers.kakao.com/docs/latest/ko/kakaotalk-message/rest-api
"""
import json
import time
from pathlib import Path

import requests

TOKEN_URL = "https://kauth.kakao.com/oauth/token"
SEND_URL = "https://kapi.kakao.com/v2/api/talk/memo/default/send"

SECRETS_DIR = Path(__file__).parent / "Secrets"
CREDENTIALS_PATH = SECRETS_DIR / "kakao_credentials.json"
TOKEN_CACHE_PATH = SECRETS_DIR / ".kakao_token_cache.json"

TOKEN_REFRESH_MARGIN_SECONDS = 300


class KakaoApiError(Exception):
    pass


class KakaoNotAuthorizedError(KakaoApiError):
    """최초 인가(kakao_auth_setup.py)가 아직 완료되지 않은 경우."""


def _load_credentials():
    with open(CREDENTIALS_PATH, "r", encoding="utf-8") as f:
        return json.load(f)["kakao"]


class KakaoClient:
    def __init__(self):
        creds = _load_credentials()
        self.rest_api_key = creds["rest_api_key"]
        self.client_secret = creds.get("client_secret") or None
        self.redirect_uri = creds["redirect_uri"]

    # ---------- 토큰 ----------
    def _read_token_cache(self):
        if not TOKEN_CACHE_PATH.exists():
            return None
        try:
            with open(TOKEN_CACHE_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, OSError):
            return None

    def _write_token_cache(self, access_token, refresh_token, expires_at):
        with open(TOKEN_CACHE_PATH, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "access_token": access_token,
                    "refresh_token": refresh_token,
                    "expires_at": expires_at,
                },
                f,
            )

    def _token_form_base(self):
        data = {"client_id": self.rest_api_key}
        if self.client_secret:
            data["client_secret"] = self.client_secret
        return data

    def _refresh_access_token(self, refresh_token):
        data = self._token_form_base()
        data.update({"grant_type": "refresh_token", "refresh_token": refresh_token})
        resp = requests.post(TOKEN_URL, data=data, timeout=10)
        if not resp.ok:
            raise KakaoApiError(f"토큰 갱신 실패: {resp.status_code} {resp.text}")
        body = resp.json()
        new_refresh_token = body.get("refresh_token", refresh_token)
        expires_at = time.time() + body["expires_in"]
        self._write_token_cache(body["access_token"], new_refresh_token, expires_at)
        return body["access_token"]

    def _get_access_token(self):
        cached = self._read_token_cache()
        if cached is None:
            raise KakaoNotAuthorizedError(
                "카카오 인가 정보가 없습니다. 먼저 kakao_auth_setup.py를 실행해 1회 인가를 완료하세요."
            )
        if cached["expires_at"] - time.time() > TOKEN_REFRESH_MARGIN_SECONDS:
            return cached["access_token"]
        return self._refresh_access_token(cached["refresh_token"])

    # ---------- 메시지 발송 ----------
    def send_text_to_me(self, text, web_url="https://developers.kakao.com", button_title="확인"):
        if len(text) > 200:
            text = text[:197] + "..."

        template_object = {
            "object_type": "text",
            "text": text,
            "link": {"web_url": web_url, "mobile_web_url": web_url},
            "button_title": button_title,
        }

        access_token = self._get_access_token()
        resp = requests.post(
            SEND_URL,
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/x-www-form-urlencoded;charset=utf-8",
            },
            data={"template_object": json.dumps(template_object, ensure_ascii=False)},
            timeout=10,
        )
        body = {}
        try:
            body = resp.json()
        except ValueError:
            pass

        if not resp.ok or body.get("result_code") != 0:
            raise KakaoApiError(f"카카오톡 전송 실패: {resp.status_code} {body or resp.text}")
        return body
