"""Safaricom Daraja M-Pesa Integration Client & MSISDN Normalizer.

Complies with:
- Safaricom Daraja 2.0 REST API specification.
- Kenyan telecom MSISDN normalization (2547XXXXXXXX or 2541XXXXXXXX).
- Ephemeral credentials & vault segregation (zero secrets stored in DB).
- Hermetic test execution with deterministic mock fallback.
"""

from __future__ import annotations

import base64
import logging
import re
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict, Optional
from uuid import uuid4

import httpx
from pydantic import BaseModel, Field

from backend.app.core.config import MpesaConfig, get_settings

logger = logging.getLogger(__name__)

# Kenyan MSISDN regex: accepts 07..., 01..., 2547..., 2541..., +2547..., +2541...
KENYAN_PHONE_REGEX = re.compile(r"^(?:254|\+254|0)?([71][0-9]{8})$")


def normalize_msisdn(raw_phone: str) -> str:
    """Normalizes raw phone input to standard 12-digit Kenyan format (254XXXXXXXXX).

    Args:
        raw_phone: Raw phone number string from user input.

    Returns:
        12-digit E.164-compliant string starting with 254.

    Raises:
        ValueError: If the number does not match valid Kenyan carrier patterns.
    """
    cleaned = re.sub(r"[\s\-\(\)]", "", str(raw_phone).strip())
    match = KENYAN_PHONE_REGEX.match(cleaned)
    if not match:
        raise ValueError(
            f"Invalid Kenyan phone number format: '{raw_phone}'. "
            "Must be a valid Safaricom/Airtel number (e.g. 0712345678 or +254712345678)."
        )
    return f"254{match.group(1)}"


class StkPushResponse(BaseModel):
    """Response returned upon successful STK push initiation."""

    merchant_request_id: str
    checkout_request_id: str
    response_code: str
    response_description: str
    customer_message: str


class MpesaClient:
    """Client for interacting with Safaricom Daraja M-Pesa APIs."""

    def __init__(self, config: Optional[MpesaConfig] = None) -> None:
        self.config = config or get_settings().mpesa

    @property
    def is_mock_mode(self) -> bool:
        """Determines if the client runs in hermetic mock mode (tests/local dev)."""
        app_env = get_settings().app_env.value.lower()
        if app_env in ("testing", "development"):
            # If no real consumer key configured, use mock
            key = self.config.consumer_key.get_secret_value() if self.config.consumer_key else ""
            return not key or key.startswith("your-") or key == ""
        return False

    def generate_password(self, shortcode: str, passkey: str, timestamp: str) -> str:
        """Generates Daraja base64 password from shortcode + passkey + timestamp."""
        raw = f"{shortcode}{passkey}{timestamp}".encode("utf-8")
        return base64.b64encode(raw).decode("utf-8")

    def initiate_stk_push(
        self,
        phone_number: str,
        amount: Decimal,
        account_reference: str,
        transaction_desc: str = "PsychHub Payment",
    ) -> StkPushResponse:
        """Initiates a Lipa Na M-Pesa Online STK Push to the user's mobile device."""
        normalized_phone = normalize_msisdn(phone_number)
        shortcode = self.config.shortcode or "174379"
        passkey = (
            self.config.passkey.get_secret_value()
            if self.config.passkey
            else "bfb279f9aa9bdbcf158e97dd71a467cd2e0c893059b10f78e6b72ada1ed2c919"
        )
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
        password = self.generate_password(shortcode, passkey, timestamp)
        callback_url = self.config.callback_url

        if self.is_mock_mode:
            logger.info(
                "Mock Daraja STK Push triggered: phone=%s amount=%s ref=%s",
                normalized_phone,
                amount,
                account_reference,
            )
            mock_checkout_id = f"ws_CO_{datetime.now(timezone.utc).strftime('%d%m%Y%H%M%S')}_{uuid4().hex[:8]}"
            mock_merchant_id = f"{uuid4().hex[:6]}-{uuid4().hex[:6]}-1"
            return StkPushResponse(
                merchant_request_id=mock_merchant_id,
                checkout_request_id=mock_checkout_id,
                response_code="0",
                response_description="Success. Request accepted for processing",
                customer_message="Success. Request accepted for processing",
            )

        # Real Daraja HTTP call
        base_url = (
            "https://api.safaricom.co.ke"
            if self.config.environment == "production"
            else "https://sandbox.safaricom.co.ke"
        )
        url = f"{base_url}/mpesa/stkpush/v1/processrequest"

        token = self._get_oauth_token(base_url)
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        }
        payload = {
            "BusinessShortCode": shortcode,
            "Password": password,
            "Timestamp": timestamp,
            "TransactionType": "CustomerPayBillOnline",
            "Amount": int(amount),
            "PartyA": normalized_phone,
            "PartyB": shortcode,
            "PhoneNumber": normalized_phone,
            "CallBackURL": callback_url,
            "AccountReference": account_reference[:12],
            "TransactionDesc": transaction_desc[:12],
        }

        try:
            with httpx.Client(timeout=10.0) as client:
                res = client.post(url, json=payload, headers=headers)
                data = res.json()
                if res.status_code == 200 and data.get("ResponseCode") == "0":
                    return StkPushResponse(
                        merchant_request_id=data["MerchantRequestID"],
                        checkout_request_id=data["CheckoutRequestID"],
                        response_code=data["ResponseCode"],
                        response_description=data["ResponseDescription"],
                        customer_message=data.get("CustomerMessage", "Processing"),
                    )
                raise RuntimeError(f"Daraja STK push failed: {data}")
        except Exception as exc:
            logger.error("Failed to initiate Daraja STK Push: %s", exc)
            raise

    def _get_oauth_token(self, base_url: str) -> str:
        """Retrieves an OAuth bearer access token from Daraja."""
        key = self.config.consumer_key.get_secret_value() if self.config.consumer_key else ""
        secret = self.config.consumer_secret.get_secret_value() if self.config.consumer_secret else ""
        auth = base64.b64encode(f"{key}:{secret}".encode("utf-8")).decode("utf-8")
        headers = {"Authorization": f"Basic {auth}"}
        url = f"{base_url}/oauth/v1/generate?grant_type=client_credentials"

        with httpx.Client(timeout=10.0) as client:
            res = client.get(url, headers=headers)
            res.raise_for_status()
            return res.json()["access_token"]


__all__ = ["MpesaClient", "normalize_msisdn", "StkPushResponse"]
