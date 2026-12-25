"""Calls to web addresses that people typed in.

The server makes these calls, so an address must never lead into our own network
(cloud metadata, internal services). They are signed the way
https://www.standardwebhooks.com describes, so ready-made libraries can check them.
"""
import base64
import hashlib
import hmac
import ipaddress
import json
import socket
import time
import uuid

import httpx

TIMEOUT_S = 10


class WebhookAddressError(ValueError):
    """The address can't be used; the text says why."""


def check_address(url: str) -> tuple[httpx.URL, str]:
    """The parsed address and the public IP it leads to right now."""
    try:
        target = httpx.URL(url)
    except httpx.InvalidURL:
        raise WebhookAddressError("this isn't a valid web address") from None
    if target.scheme != "https" or not target.host:
        raise WebhookAddressError("it must start with https://")
    try:
        found = socket.getaddrinfo(target.host, target.port or 443, socket.AF_INET, socket.SOCK_STREAM)
    except (OSError, UnicodeError):
        raise WebhookAddressError("this host can't be found") from None
    addresses = {entry[4][0] for entry in found}
    for address in addresses:
        ip = ipaddress.ip_address(address)
        if not ip.is_global or ip.is_multicast:
            raise WebhookAddressError("this host isn't on the public internet")
    return target, min(addresses)


def post_signed(url: str, payload: dict, secret: str) -> None:
    """Send ``payload``. Raises unless the receiver answers with a success (2xx)."""
    target, ip = check_address(url)
    body = json.dumps(payload).encode()
    message_id, now = f"msg_{uuid.uuid4().hex}", str(int(time.time()))
    headers = {
        "Host": target.netloc.decode(),
        "Content-Type": "application/json",
        "User-Agent": "JobLens-Webhook/1.0",
        "webhook-id": message_id,
        "webhook-timestamp": now,
        "webhook-signature": sign(secret, message_id, now, body),
    }
    # Go to the address that was checked. Looking the name up again could give another
    # one. The certificate still has to belong to the name.
    with httpx.Client(timeout=TIMEOUT_S, trust_env=False) as client, client.stream(
        "POST", target.copy_with(host=ip), content=body, headers=headers,
        extensions={"sni_hostname": target.host},
    ) as answer:
        if not answer.is_success:  # a redirect counts as an error too: it could lead anywhere
            raise httpx.HTTPStatusError(
                f"the receiver answered with {answer.status_code}", request=answer.request, response=answer
            )


def sign(secret: str, message_id: str, timestamp: str, body: bytes) -> str:
    key = base64.b64decode(secret.removeprefix("whsec_"))
    digest = hmac.new(key, f"{message_id}.{timestamp}.".encode() + body, hashlib.sha256).digest()
    return "v1," + base64.b64encode(digest).decode()
