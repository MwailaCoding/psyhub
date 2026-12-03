"""External Email (Brevo) & SMS (Africa's Talking) Delivery Transports + Console Adapters."""
from __future__ import annotations

from dataclasses import dataclass, field
import logging
from threading import Lock
from typing import Any, Dict, List, Optional, Protocol
import uuid

import httpx

from backend.app.core.config import AppEnvironment, get_settings

logger = logging.getLogger(__name__)


@dataclass
class DeliveryDispatchResult:
    success: bool
    provider: str
    provider_reference: Optional[str] = None
    error_details: Optional[str] = None


class EmailTransportProtocol(Protocol):
    def send_email(
        self,
        *,
        to_email: str,
        subject: str,
        text_body: str,
        html_body: Optional[str] = None,
    ) -> DeliveryDispatchResult:
        ...


class SmsTransportProtocol(Protocol):
    def send_sms(
        self,
        *,
        to_phone: str,
        message: str,
    ) -> DeliveryDispatchResult:
        ...


_CONSOLE_LOCK = Lock()
_CONSOLE_SENT_EMAILS: List[Dict[str, Any]] = []
_CONSOLE_SENT_SMS: List[Dict[str, Any]] = []


def clear_console_outbox() -> None:
    with _CONSOLE_LOCK:
        _CONSOLE_SENT_EMAILS.clear()
        _CONSOLE_SENT_SMS.clear()


def get_console_sent_emails() -> List[Dict[str, Any]]:
    with _CONSOLE_LOCK:
        return list(_CONSOLE_SENT_EMAILS)


def get_console_sent_sms() -> List[Dict[str, Any]]:
    with _CONSOLE_LOCK:
        return list(_CONSOLE_SENT_SMS)


class ConsoleEmailTransport:
    """Structured local/test email adapter recording dispatched payloads without network calls."""

    def __init__(self, from_email: str = "notifications@psychhub.ke", from_name: str = "PsychHub Africa"):
        self.from_email = from_email
        self.from_name = from_name

    def send_email(
        self,
        *,
        to_email: str,
        subject: str,
        text_body: str,
        html_body: Optional[str] = None,
    ) -> DeliveryDispatchResult:
        ref = f"console-email-{uuid.uuid4().hex[:12]}"
        record = {
            "provider_reference": ref,
            "from": f"{self.from_name} <{self.from_email}>",
            "to_email": to_email,
            "subject": subject,
            "text_body": text_body,
            "html_body": html_body,
        }
        with _CONSOLE_LOCK:
            _CONSOLE_SENT_EMAILS.append(record)
        logger.info("ConsoleEmailTransport dispatched '%s' -> %s (ref=%s)", subject, to_email, ref)
        return DeliveryDispatchResult(success=True, provider="console", provider_reference=ref)


class BrevoEmailTransport:
    """Brevo REST v3 transactional email client (/v3/smtp/email)."""

    API_URL = "https://api.brevo.com/v3/smtp/email"

    def __init__(
        self,
        api_key: str,
        sender_email: str,
        sender_name: str,
        http_client: Optional[httpx.Client] = None,
    ):
        self.api_key = api_key
        self.sender_email = sender_email
        self.sender_name = sender_name
        self._client = http_client

    def send_email(
        self,
        *,
        to_email: str,
        subject: str,
        text_body: str,
        html_body: Optional[str] = None,
    ) -> DeliveryDispatchResult:
        payload: Dict[str, Any] = {
            "sender": {"name": self.sender_name, "email": self.sender_email},
            "to": [{"email": to_email}],
            "subject": subject,
            "textContent": text_body,
        }
        if html_body:
            payload["htmlContent"] = html_body

        headers = {
            "api-key": self.api_key,
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        try:
            if self._client is not None:
                resp = self._client.post(self.API_URL, json=payload, headers=headers, timeout=10.0)
            else:
                with httpx.Client(timeout=10.0) as client:
                    resp = client.post(self.API_URL, json=payload, headers=headers)
            if 200 <= resp.status_code < 300:
                data = resp.json() if resp.content else {}
                return DeliveryDispatchResult(
                    success=True,
                    provider="brevo",
                    provider_reference=str(data.get("messageId") or f"brevo-{uuid.uuid4().hex[:10]}"),
                )
            return DeliveryDispatchResult(
                success=False,
                provider="brevo",
                error_details=f"Brevo HTTP {resp.status_code}: {resp.text[:300]}",
            )
        except Exception as exc:
            return DeliveryDispatchResult(success=False, provider="brevo", error_details=str(exc))


class ConsoleSmsTransport:
    """Structured local/test SMS adapter recording SMS messages without network calls."""

    def __init__(self, sender_id: str = "PSYCHHUB"):
        self.sender_id = sender_id

    def send_sms(self, *, to_phone: str, message: str) -> DeliveryDispatchResult:
        ref = f"console-sms-{uuid.uuid4().hex[:12]}"
        with _CONSOLE_LOCK:
            _CONSOLE_SENT_SMS.append(
                {
                    "provider_reference": ref,
                    "from": self.sender_id,
                    "to_phone": to_phone,
                    "message": message,
                }
            )
        logger.info("ConsoleSmsTransport dispatched SMS -> %s (ref=%s)", to_phone, ref)
        return DeliveryDispatchResult(success=True, provider="console", provider_reference=ref)


class AfricasTalkingSmsTransport:
    """Africa's Talking REST SMS client."""

    SANDBOX_URL = "https://api.sandbox.africastalking.com/version1/messaging"
    LIVE_URL = "https://api.africastalking.com/version1/messaging"

    def __init__(
        self,
        username: str,
        api_key: str,
        sender_id: str = "PSYCHHUB",
        http_client: Optional[httpx.Client] = None,
    ):
        self.username = username
        self.api_key = api_key
        self.sender_id = sender_id
        self._client = http_client

    def send_sms(self, *, to_phone: str, message: str) -> DeliveryDispatchResult:
        url = self.SANDBOX_URL if self.username.lower() == "sandbox" else self.LIVE_URL
        headers = {
            "apiKey": self.api_key,
            "Accept": "application/json",
            "Content-Type": "application/x-www-form-urlencoded",
        }
        data = {
            "username": self.username,
            "to": to_phone,
            "message": message,
            "from": self.sender_id,
        }
        try:
            if self._client is not None:
                resp = self._client.post(url, data=data, headers=headers, timeout=10.0)
            else:
                with httpx.Client(timeout=10.0) as client:
                    resp = client.post(url, data=data, headers=headers)
            if 200 <= resp.status_code < 300:
                return DeliveryDispatchResult(
                    success=True,
                    provider="africastalking",
                    provider_reference=f"at-{uuid.uuid4().hex[:10]}",
                )
            return DeliveryDispatchResult(
                success=False,
                provider="africastalking",
                error_details=f"Africa's Talking HTTP {resp.status_code}: {resp.text[:300]}",
            )
        except Exception as exc:
            return DeliveryDispatchResult(success=False, provider="africastalking", error_details=str(exc))


def get_email_transport() -> EmailTransportProtocol:
    settings = get_settings()
    cfg = settings.email
    prov = cfg.provider.lower().strip()
    api_key = cfg.brevo_api_key.get_secret_value().strip() if cfg.brevo_api_key else ""
    sender_email = cfg.brevo_sender_email or cfg.from_address
    sender_name = cfg.brevo_sender_name or cfg.from_name

    if prov == "brevo" and api_key and not api_key.startswith("your-"):
        return BrevoEmailTransport(api_key=api_key, sender_email=sender_email, sender_name=sender_name)
    if prov == "brevo" and settings.app_env in (AppEnvironment.STAGING, AppEnvironment.PRODUCTION):
        raise RuntimeError("BREVO_API_KEY is required in staging/production when EMAIL_PROVIDER=brevo.")
    return ConsoleEmailTransport(from_email=sender_email, from_name=sender_name)


def get_sms_transport() -> SmsTransportProtocol:
    settings = get_settings()
    cfg = settings.sms
    prov = cfg.provider.lower().strip()
    api_key = cfg.africastalking_api_key.get_secret_value().strip() if cfg.africastalking_api_key else ""

    if prov == "africastalking" and api_key and not api_key.startswith("your-"):
        return AfricasTalkingSmsTransport(
            username=cfg.africastalking_username,
            api_key=api_key,
            sender_id=cfg.africastalking_from,
        )
    if prov == "africastalking" and settings.app_env in (AppEnvironment.STAGING, AppEnvironment.PRODUCTION):
        raise RuntimeError("AFRICASTALKING_API_KEY is required in staging/production when SMS_PROVIDER=africastalking.")
    return ConsoleSmsTransport(sender_id=cfg.africastalking_from)
