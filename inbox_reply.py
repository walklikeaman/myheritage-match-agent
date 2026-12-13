"""
Send ONE reply into a MyHeritage message thread and check that it arrived.

Usage:
  python3 inbox_reply.py mailthread-227325138 reply.txt          # send + verify
  python3 inbox_reply.py mailthread-227325138 reply.txt --dry-run  # open, fill, do not send

Sending is outward and cannot be undone. Only run it for a reply Nikita approved
(docs/RULES.md §3.1). Nikita 2026-12-13: replies that explain he merges trees through
Smart Matches, honest where there is no data, only people born before 1925, may go out
without asking each time. Never run this while the background runner is in a session.

Selectors verified live 2026-12-13 (wiki/concepts/selectors.md "Inbox"):
  textarea[data-automations=thread_message_input_textarea]
  button[data-automations=chat_input_button]   (class "disabled" while empty)
"""

import argparse
import asyncio
import sys
from pathlib import Path

from playwright.async_api import async_playwright

from auth.browser_auth import create_browser_context
from browser.inbox import OWN_NAME, THREAD_URL, parse_messages

BOX = "textarea[data-automations=thread_message_input_textarea]"
SEND = "button[data-automations=chat_input_button]"


async def send(thread: str, text: str, dry_run: bool) -> bool:
    async with async_playwright() as p:
        ctx = await create_browser_context(p, headless=True, new_headless=True)
        page = await ctx.new_page()
        bodies: list[str] = []

        async def on_resp(r) -> None:
            if "fetch_thread_messages" in r.url:
                try:
                    bodies.append(await r.text())
                except Exception as e:  # noqa: BLE001
                    print(f"could not read a messages response: {e!r}")

        page.on("response", on_resp)
        try:
            await page.goto(THREAD_URL.format(thread=thread), wait_until="domcontentloaded")
            await page.wait_for_timeout(7000)
            box = page.locator(BOX)
            await box.click()
            await box.fill(text)
            await page.wait_for_timeout(1000)
            btn = page.locator(SEND)
            if "disabled" in (await btn.get_attribute("class") or ""):
                print("NOT SENT: the send button stayed disabled")
                return False
            if dry_run:
                print("DRY RUN: filled, not sent")
                return True
            await btn.click()
            await page.wait_for_timeout(5000)
            bodies.clear()
            await page.reload(wait_until="domcontentloaded")
            await page.wait_for_timeout(7000)
            for b in bodies:
                msgs = parse_messages(b)
                if msgs and msgs[-1]["sender"] == OWN_NAME and msgs[-1]["body"].strip()[:40] == text[:40]:
                    print(f"SENT_OK {thread} at {msgs[-1]['time']}")
                    return True
            print(f"NOT VERIFIED {thread}: check the thread by hand")
            return False
        finally:
            await ctx.close()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("thread", help="mailthread-<n>")
    ap.add_argument("text_file", type=Path)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    text = a.text_file.read_text(encoding="utf-8").strip()
    if not text:
        print("empty reply")
        return 2
    return 0 if asyncio.run(send(a.thread, text, a.dry_run)) else 1


if __name__ == "__main__":
    sys.exit(main())
