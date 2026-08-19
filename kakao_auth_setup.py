"""카카오톡 "나에게 보내기" 최초 1회 인가 스크립트.

Stock/Secrets/kakao_credentials.json 에 rest_api_key / redirect_uri (와 선택적으로
client_secret)를 먼저 저장한 뒤 이 스크립트를 실행한다.
브라우저가 열리면 카카오 계정으로 로그인하고 동의하면 되고, 그 후 access_token/refresh_token이
Stock/Secrets/.kakao_token_cache.json 에 저장된다. 이후로는 kakao_client.py가 자동으로 토큰을 갱신하므로
이 스크립트를 다시 실행할 필요는 없다 (refresh_token이 만료되거나 동의를 철회한 경우만 재실행).
"""
import json
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlencode, urlparse

import requests

from kakao_client import CREDENTIALS_PATH, TOKEN_CACHE_PATH, TOKEN_URL, _load_credentials

AUTHORIZE_URL = "https://kauth.kakao.com/oauth/authorize"

_captured_code = {}


class _CallbackHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        query = parse_qs(urlparse(self.path).query)
        if "code" in query:
            _captured_code["code"] = query["code"][0]
            message = "인가가 완료되었습니다. 이 창은 닫으셔도 됩니다."
        else:
            _captured_code["error"] = query.get("error_description", ["알 수 없는 오류"])[0]
            message = f"인가 실패: {_captured_code['error']}"

        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(f"<html><body><h3>{message}</h3></body></html>".encode("utf-8"))

    def log_message(self, format, *args):
        pass  # 콘솔 로그 억제


def main():
    creds = _load_credentials()
    redirect_uri = creds["redirect_uri"]
    parsed = urlparse(redirect_uri)
    port = parsed.port or 8899

    params = {
        "client_id": creds["rest_api_key"],
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": "talk_message",
    }
    auth_url = f"{AUTHORIZE_URL}?{urlencode(params)}"

    print(f"브라우저에서 카카오 로그인 페이지를 엽니다:\n{auth_url}\n")
    print(f"(자동으로 안 열리면 위 URL을 직접 브라우저에 붙여넣으세요. 로컬 서버가 {parsed.hostname}:{port} 에서 대기 중입니다.)")
    webbrowser.open(auth_url)

    server = HTTPServer((parsed.hostname or "localhost", port), _CallbackHandler)
    server.handle_request()  # 콜백 1회만 받고 종료

    if "error" in _captured_code:
        raise SystemExit(f"인가 실패: {_captured_code['error']}")

    code = _captured_code["code"]

    data = {
        "grant_type": "authorization_code",
        "client_id": creds["rest_api_key"],
        "redirect_uri": redirect_uri,
        "code": code,
    }
    if creds.get("client_secret"):
        data["client_secret"] = creds["client_secret"]

    resp = requests.post(TOKEN_URL, data=data, timeout=10)
    if not resp.ok:
        raise SystemExit(f"토큰 발급 실패: {resp.status_code} {resp.text}")

    body = resp.json()
    with open(TOKEN_CACHE_PATH, "w", encoding="utf-8") as f:
        json.dump(
            {
                "access_token": body["access_token"],
                "refresh_token": body["refresh_token"],
                "expires_at": time.time() + body["expires_in"],
            },
            f,
        )

    print("인가 완료! 토큰이 저장되었습니다:", TOKEN_CACHE_PATH)


if __name__ == "__main__":
    main()
