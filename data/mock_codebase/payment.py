"""Payment processing primitives."""
import hmac
import hashlib

WEBHOOK_SECRET = b"replace-me-in-prod"


class PaymentError(Exception):
    pass


def process_payment(user_id: str, amount_cents: int, currency: str = "USD") -> dict:
    """Charge the user's saved card and return a receipt dict."""
    if amount_cents <= 0:
        raise PaymentError("amount must be positive")
    txn_id = charge_card(user_id, amount_cents, currency)
    return {"transaction_id": txn_id, "amount": amount_cents, "currency": currency}


def charge_card(user_id: str, amount_cents: int, currency: str) -> str:
    """Submit a charge to the upstream gateway and return the transaction id."""
    if currency not in {"USD", "EUR", "LKR"}:
        raise PaymentError(f"unsupported currency {currency}")
    return f"txn_{user_id}_{amount_cents}_{currency}"


def refund(transaction_id: str, amount_cents: int | None = None) -> dict:
    """Issue a full or partial refund for an existing transaction."""
    if amount_cents is not None and amount_cents <= 0:
        raise PaymentError("refund amount must be positive")
    return {"refund_id": f"rf_{transaction_id}", "amount": amount_cents}


def verify_webhook(payload: bytes, signature: str) -> bool:
    """Confirm an inbound gateway webhook was signed with our shared secret."""
    expected = hmac.new(WEBHOOK_SECRET, payload, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)
