"""토스증권 실계좌 매수/매도 CLI.

샌드박스가 없으므로 이 스크립트가 실행하는 주문은 전부 실제로 체결된다.
기본적으로 예상 주문 금액이 소액 상한(MAX_ORDER_USD / MAX_ORDER_KRW)을 넘으면
실수 방지를 위해 --force 없이는 거부한다.

예시:
  python trade.py --symbol AAPL --side BUY --order-type MARKET --qty 1
  python trade.py --symbol AAPL --side BUY --order-type MARKET --amount 10
  python trade.py --symbol 005930 --side BUY --order-type LIMIT --qty 1 --price 70000
"""
import argparse
import sys
import time

from toss_client import TossClient, TossApiError
from kakao_client import KakaoClient, KakaoApiError

MAX_ORDER_USD = 50
MAX_ORDER_KRW = 70000


def estimate_order_value(client, args):
    """(currency, estimated_value) 를 최대한 계산해서 반환. 모르면 (None, None)."""
    if args.amount is not None:
        return "USD", float(args.amount)  # orderAmount는 미국 시장가 전용(달러)

    if args.qty is not None:
        if args.order_type == "LIMIT" and args.price is not None:
            return None, float(args.price) * float(args.qty)

        try:
            ob = client.get_orderbook(args.symbol)
            book_side = ob["asks"] if args.side == "BUY" else ob["bids"]
            if book_side:
                best_price = float(book_side[0]["price"])
                return ob.get("currency"), best_price * float(args.qty)
        except Exception:
            pass

    return None, None


def over_safety_cap(currency, value):
    if value is None:
        return None  # 알 수 없음
    if currency == "KRW":
        return value > MAX_ORDER_KRW
    return value > MAX_ORDER_USD  # USD 또는 미확인 통화는 USD 기준으로 보수적으로 취급


def main():
    parser = argparse.ArgumentParser(description="토스증권 실계좌 주문 실행")
    parser.add_argument("--symbol", required=True, help="KRX 6자리 코드 또는 미국 티커 (예: 005930, AAPL)")
    parser.add_argument("--side", required=True, choices=["BUY", "SELL"])
    parser.add_argument("--order-type", required=True, choices=["LIMIT", "MARKET"], dest="order_type")
    parser.add_argument("--qty", type=str, default=None, help="주문 수량 (해외 시장가 매도는 소수 가능)")
    parser.add_argument("--amount", type=str, default=None, help="주문 금액, 미국 시장가 매수 전용 (달러)")
    parser.add_argument("--price", type=str, default=None, help="지정가 주문 가격 (LIMIT일 때 필수)")
    parser.add_argument("--tif", default="DAY", choices=["DAY", "CLS"], help="Time in force")
    parser.add_argument("--client-order-id", default=None, dest="client_order_id")
    parser.add_argument("--force", action="store_true", help="소액 상한을 넘거나 예상 금액을 알 수 없어도 강행")
    parser.add_argument("--reason", default=None, help="매매 사유 (카카오톡 알림에 함께 표시됨)")
    args = parser.parse_args()

    if args.qty is None and args.amount is None:
        parser.error("--qty 또는 --amount 중 하나는 필수입니다")
    if args.order_type == "LIMIT" and args.price is None:
        parser.error("LIMIT 주문은 --price가 필수입니다")

    client = TossClient()

    currency, value = estimate_order_value(client, args)
    over_cap = over_safety_cap(currency, value)

    print(f"주문 요약: {args.symbol} {args.side} {args.order_type} "
          f"qty={args.qty} amount={args.amount} price={args.price} tif={args.tif}")
    if value is not None:
        print(f"예상 주문 금액: {value:,.2f} {currency or ''}".strip())
    else:
        print("예상 주문 금액을 계산할 수 없습니다 (호가 조회 실패 등)")

    if not args.force and (over_cap is True or over_cap is None):
        reason = "소액 상한을 초과합니다" if over_cap else "예상 금액을 확인할 수 없습니다"
        print(f"안전장치: {reason}. 강행하려면 --force 를 추가하세요.", file=sys.stderr)
        sys.exit(2)

    try:
        result = client.place_order(
            symbol=args.symbol,
            side=args.side,
            order_type=args.order_type,
            quantity=args.qty,
            price=args.price,
            order_amount=args.amount,
            time_in_force=args.tif,
            client_order_id=args.client_order_id,
        )
    except TossApiError as e:
        print(f"주문 실패: {e}", file=sys.stderr)
        sys.exit(1)

    order_id = result["orderId"]
    print(f"주문 접수 완료. orderId={order_id}")

    detail = None
    for _ in range(3):
        time.sleep(1.5)
        detail = client.get_order(order_id)
        status = detail["status"]
        print(f"상태: {status}")
        if status not in ("PENDING", "SUBMITTED", "ACCEPTED"):
            execution = detail.get("execution") or {}
            print(f"체결 수량: {execution.get('filledQuantity')} / "
                  f"평균 체결가: {execution.get('averageFilledPrice')} / "
                  f"체결 금액: {execution.get('filledAmount')}")
            break

    notify_kakao(args, order_id, detail)


def notify_kakao(args, order_id, detail):
    execution = (detail.get("execution") or {}) if detail else {}
    side_kr = "매수" if args.side == "BUY" else "매도"
    text = (
        f"[매매 알림] {args.symbol} {side_kr}\n"
        f"체결수량: {execution.get('filledQuantity', '-')}\n"
        f"평균체결가: {execution.get('averageFilledPrice', '-')}\n"
        f"체결금액: {execution.get('filledAmount', '-')}"
    )
    if args.reason:
        text += f"\n사유: {args.reason}"
    try:
        KakaoClient().send_text_to_me(text)
        print("카카오톡 알림 전송 완료")
    except KakaoApiError as e:
        print(f"카카오톡 알림 전송 실패(매매 결과에는 영향 없음): {e}", file=sys.stderr)
    except FileNotFoundError:
        print("카카오톡 알림 설정이 안 되어 있어 알림을 건너뜁니다 (Secrets/kakao_credentials.json 없음)", file=sys.stderr)


if __name__ == "__main__":
    main()
