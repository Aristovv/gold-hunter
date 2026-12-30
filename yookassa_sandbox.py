#!/usr/bin/env python3
"""Isolated YooKassa sandbox smoke test. Never touches the game database."""
import base64
import json
import os
import sqlite3
import sys
import uuid
from pathlib import Path
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse

ROOT = Path(os.environ.get("BLOGGER_YOOKASSA_TEST_ROOT", "/etc/gold-hunter"))
AMOUNT = {"value": "10.00", "currency": "RUB"}
SHOP = "1585034"
RETURN = "https://vk.ru/app54946097"

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

def config():
    settings = {}
    file = ROOT / "yookassa-test.env"
    if file.stat().st_mode & 0o077:
        raise ValueError("Unsafe secret file permissions")
    for line in file.read_text().splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            settings[k] = v
    if settings.get("YOOKASSA_SHOP_ID") != SHOP:
        raise ValueError("Unexpected shop ID")
    key = settings.get("YOOKASSA_SECRET_KEY", "")
    if not key.startswith("test_") or len(key) < 16:
        raise ValueError("Test key required; live keys are refused")
    return key

def api(key, payment_id=None, payload=None, idem=None):
    if payment_id is not None:
        payment_id = str(uuid.UUID(payment_id))
    url = "https://api.yookassa.ru/v3/payments" + ("/" + payment_id if payment_id else "")
    auth = base64.b64encode((SHOP + ":" + key).encode()).decode()
    headers = {"Authorization": "Basic " + auth, "Accept": "application/json"}
    if payload is not None:
        headers.update({"Content-Type": "application/json", "Idempotence-Key": idem})
    request = Request(url, data=json.dumps(payload).encode() if payload is not None else None, headers=headers)
    with build_opener(NoRedirect()).open(request, timeout=20) as response:
        return json.load(response)

def setup(db):
    db.execute("CREATE TABLE IF NOT EXISTS sandbox_order (token TEXT PRIMARY KEY, payment_id TEXT UNIQUE)")
    db.execute("CREATE TABLE IF NOT EXISTS sandbox_credit (token TEXT PRIMARY KEY, credits INTEGER NOT NULL)")
    db.commit()

def order(db):
    db.execute("BEGIN IMMEDIATE")
    row = db.execute("SELECT token,payment_id FROM sandbox_order LIMIT 1").fetchone()
    if row is None:
        row = (str(uuid.uuid4()), None)
        db.execute("INSERT INTO sandbox_order VALUES (?,?)", row)
    db.commit()
    return row

def verify(data, token, payment_id=None):
    if data.get("test") is not True:
        raise ValueError("Not a sandbox payment")
    if data.get("amount") != AMOUNT or str(data.get("recipient", {}).get("account_id")) != SHOP:
        raise ValueError("Payment amount/shop mismatch")
    if data.get("metadata", {}).get("sandbox_order") != token:
        raise ValueError("Order metadata mismatch")
    pid = str(uuid.UUID(data["id"]))
    if payment_id and pid != payment_id:
        raise ValueError("Payment ID mismatch")
    return pid

def apply(db, payment, token, pid):
    verify(payment, token, pid)
    status = payment.get("status")
    if status == "succeeded":
        if payment.get("paid") is not True:
            raise ValueError("Payment not confirmed")
        db.execute("INSERT OR IGNORE INTO sandbox_credit VALUES (?,100)", (token,))
        db.commit()
    return status, db.execute("SELECT COALESCE(SUM(credits),0) FROM sandbox_credit").fetchone()[0]

def checkout_url(data):
    url = data.get("confirmation", {}).get("confirmation_url")
    if url:
        p = urlparse(url)
        host = p.hostname or ""
        if p.scheme != "https" or not any(host == d or host.endswith("." + d) for d in ("yoomoney.ru", "yookassa.ru")) or p.username or p.password:
            raise ValueError("Unexpected checkout URL")
    return url

def run(action):
    os.umask(0o077)
    key = config()
    with sqlite3.connect(ROOT / "yookassa-sandbox.sqlite3") as db:
        setup(db)
        token, pid = order(db)
        if not pid:
            if action != "create":
                raise ValueError("Run create first")
            payload = {"amount": AMOUNT, "capture": True,
                       "confirmation": {"type": "redirect", "return_url": RETURN},
                       "description": "Blogger sandbox test (no real purchase)",
                       "metadata": {"sandbox_order": token}}
            data = api(key, payload=payload, idem=token)
            pid = verify(data, token)
            db.execute("UPDATE sandbox_order SET payment_id=? WHERE token=?", (pid, token))
            db.commit()
        else:
            data = api(key, payment_id=pid)
        status, credits = apply(db, data, token, pid)
        print("TEST ONLY | status:", status, "| sandbox credits:", credits)
        print("Payment ID:", pid)
        if status == "pending" and action == "create":
            url = checkout_url(data)
            if url:
                print("Open test checkout:", url)
        print("No changes to actual player balances.")

if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in ("create", "check"):
        sys.exit("Usage: yookassa_sandbox.py create|check")
    try:
        run(sys.argv[1])
    except HTTPError as e:
        sys.exit("YooKassa API HTTP " + str(e.code) + " (credentials and response body hidden)")
    except (URLError, TimeoutError):
        sys.exit("YooKassa connection failed; rerun the same command to retry.")
    except (OSError, ValueError, KeyError) as e:
        sys.exit("Sandbox stopped: " + type(e).__name__ + ". Check configuration and payment.")

