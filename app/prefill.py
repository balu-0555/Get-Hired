from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any


def _split_name(full_name: str) -> tuple[str, str]:
    parts = (full_name or "").strip().split()
    if not parts:
        return "", ""
    if len(parts) == 1:
        return parts[0], ""
    return parts[0], " ".join(parts[1:])


def _fill_first_visible(page: Any, selectors: list[str], value: str) -> bool:
    if not value:
        return False
    for sel in selectors:
        try:
            loc = page.locator(sel).first
            if loc.count() > 0 and loc.is_visible():
                existing = (loc.input_value(timeout=1000) or "").strip()
                if not existing:
                    loc.fill(value, timeout=2000)
                    return True
        except Exception:
            continue
    return False


def _prefill_sync(url: str, profile: dict[str, Any], pdf_path: str = "") -> dict[str, Any]:
    """Open a real visible Chromium browser, pre-fill standard fields & upload PDF, NEVER auto-submit."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError(
            "Playwright is not installed. Run: pip install playwright && playwright install chromium"
        ) from exc

    identity = profile.get("identity") or {}
    full_name = str(identity.get("full_name") or "").strip()
    first_name, last_name = _split_name(full_name)
    email = str(identity.get("email") or "").strip()
    phone = str(identity.get("phone") or "").strip()
    location = str(identity.get("location") or "").strip()
    linkedin = str(identity.get("linkedin") or "").strip()
    github = str(identity.get("github") or "").strip()
    portfolio = str(identity.get("portfolio") or "").strip()

    filled_fields: list[str] = []
    uploaded_resume = False

    with sync_playwright() as p:
        # Use non-headless browser so the user always sees, reviews, solves any CAPTCHA, and submits manually.
        browser = p.chromium.launch(headless=False)
        context = browser.new_context()
        page = context.new_page()
        page.goto(url, wait_until="domcontentloaded", timeout=30000)
        page.wait_for_timeout(1500)

        field_specs = [
            ("First Name", [
                'input[name*="first" i]', 'input[id*="first" i]', 'input[autocomplete="given-name"]',
                'input[aria-label*="first name" i]',
            ], first_name),
            ("Last Name", [
                'input[name*="last" i]', 'input[id*="last" i]', 'input[autocomplete="family-name"]',
                'input[aria-label*="last name" i]',
            ], last_name),
            ("Full Name", [
                'input[name="name" i]', 'input[id="name" i]', 'input[autocomplete="name"]',
                'input[aria-label*="full name" i]',
            ], full_name),
            ("Email", [
                'input[type="email"]', 'input[name*="email" i]', 'input[id*="email" i]',
                'input[autocomplete="email"]',
            ], email),
            ("Phone", [
                'input[type="tel"]', 'input[name*="phone" i]', 'input[id*="phone" i]',
                'input[autocomplete="tel"]',
            ], phone),
            ("Location", [
                'input[name*="location" i]', 'input[name*="city" i]', 'input[id*="location" i]',
            ], location),
            ("LinkedIn", [
                'input[name*="linkedin" i]', 'input[id*="linkedin" i]', 'input[placeholder*="linkedin" i]',
                'input[aria-label*="linkedin" i]',
            ], linkedin),
            ("GitHub", [
                'input[name*="github" i]', 'input[id*="github" i]', 'input[placeholder*="github" i]',
                'input[aria-label*="github" i]',
            ], github),
            ("Portfolio", [
                'input[name*="portfolio" i]', 'input[name*="website" i]', 'input[id*="website" i]',
            ], portfolio),
        ]

        for label, selectors, value in field_specs:
            if _fill_first_visible(page, selectors, value):
                filled_fields.append(label)

        # Attach tailored PDF resume if a file input is visible on the page
        if pdf_path and Path(pdf_path).exists():
            try:
                file_input = page.locator('input[type="file"]').first
                if file_input.count() > 0:
                    file_input.set_input_files(str(pdf_path), timeout=3000)
                    uploaded_resume = True
            except Exception:
                uploaded_resume = False

        # Leave browser open for human review & manual Submit (wait up to 15 min or until user closes tab/browser)
        try:
            page.wait_for_event("close", timeout=15 * 60 * 1000)
        except Exception:
            pass
        finally:
            try:
                browser.close()
            except Exception:
                pass

    return {
        "url": url,
        "filled_fields": filled_fields,
        "uploaded_resume": uploaded_resume,
        "auto_submitted": False,
    }


async def launch_prefill_assist(url: str, profile: dict[str, Any], pdf_path: str = "") -> dict[str, Any]:
    if not url or not url.startswith(("http://", "https://")):
        raise ValueError("Job does not have a valid http/https application URL.")
    return await asyncio.to_thread(_prefill_sync, url, profile, pdf_path)
