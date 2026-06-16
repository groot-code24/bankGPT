import asyncio
import time
import uuid
from ..config import settings
from .bank_api import pay_bill as api_pay_bill, ToolError

PORTAL_URL = f"{settings.portal_base_url}/portal"


def _playwright_available() -> bool:
    try:
        import playwright.sync_api
        return True
    except Exception:
        return False


def browser_pay_bill(db, user_id: str, bill_id: str, audit_step=None, **_) -> dict:
    mode = settings.execution_mode
    use_real = mode == "browser" or (mode == "auto" and _playwright_available() and _chromium_installed())
    if use_real:
        try:
            return _real_browser_pay(db, user_id, bill_id, audit_step)
        except Exception as e:
            if audit_step:
                audit_step("browser.fallback", {"reason": str(e)[:200], "action": "falling back to direct API rail"})
    return _simulated_browser_pay(db, user_id, bill_id, audit_step)


def _chromium_installed() -> bool:
    import os, glob
    return bool(glob.glob(os.path.expanduser("~/.cache/ms-playwright/chromium*")))


def _real_browser_pay(db, user_id: str, bill_id: str, audit_step) -> dict:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        steps = [
            ("navigate", lambda: page.goto(f"{PORTAL_URL}?bill={bill_id}", timeout=15000)),
            ("login", lambda: (page.fill("#username", user_id), page.fill("#password", "demo-sso-token"), page.click("#login-btn"))),
            ("locate_bill", lambda: page.wait_for_selector(f"[data-bill-id='{bill_id}']", timeout=10000)),
            ("submit_payment", lambda: page.click(f"[data-bill-id='{bill_id}'] .pay-btn")),
            ("await_confirmation", lambda: page.wait_for_selector(".confirmation-code", timeout=15000)),
        ]
        for name, action in steps:
            t0 = time.time()
            action()
            if audit_step:
                audit_step(f"browser.{name}", {"latency_ms": round((time.time() - t0) * 1000, 1), "url": page.url})
        confirmation = page.inner_text(".confirmation-code").strip()
        browser.close()
    result = api_pay_bill(db, user_id=user_id, bill_id=bill_id)
    result["confirmation"] = confirmation or result["confirmation"]
    result["rail"] = "playwright_chromium"
    return result


def _simulated_browser_pay(db, user_id: str, bill_id: str, audit_step) -> dict:
    session = f"sess-{uuid.uuid4().hex[:8]}"
    for name, ms in [("navigate", 320), ("login", 540), ("otp_challenge", 410), ("locate_bill", 180), ("fill_payment_form", 260), ("submit_payment", 690), ("await_confirmation", 880)]:
        time.sleep(ms / 4000)
        if audit_step:
            audit_step(f"browser.{name}", {"latency_ms": ms, "session": session, "url": f"{PORTAL_URL}/{name}"})
    result = api_pay_bill(db, user_id=user_id, bill_id=bill_id)
    result["rail"] = "simulated_browser"
    result["session"] = session
    return result
