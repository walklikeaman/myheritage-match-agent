"""
Read-only pass over the MyHeritage inbox (messages from other members).

Why (Nikita, 2026-11-27): relatives write to him after Smart Matches are confirmed,
asking how the trees connect. He has no time to read them all. Stage 1 only READS:
it saves each message to data/inbox.jsonl (deduplicated) so inbox_triage.py can sort
them and prepare drafts. Nothing is ever sent from here (docs/RULES.md §3.1, §3.10).

Runs inside the same browser session as the matches run (main.py --inbox), after the
matches loop, only when that loop was not blocked. One list page plus at most
INBOX_MAX_THREADS thread pages per session, with human-like pauses.

Since 2026-12 the inbox lives at /messaging-center. The reader does not parse HTML: it
takes the GraphQL responses the page loads (thread list, then each thread's messages),
verified live on 2026-12-13. If no list arrives, it saves recon to recon/inbox/
(git-ignored). See wiki/concepts/inbox.md and wiki/concepts/selectors.md "Inbox".

Side effect to know about: opening a thread on MyHeritage usually marks it as read.
"""

import asyncio
import hashlib
import json
import random
import re
from datetime import UTC, datetime
from pathlib import Path

from loguru import logger
from playwright.async_api import Page
from playwright.async_api import TimeoutError as PWTimeoutError

from browser.smart_matches import _IS_BOT_CHALLENGE
from config import BASE_DIR, BASE_URL, INBOX_FILE, INBOX_MAX_THREADS

INBOX_URL = f"{BASE_URL}/messaging-center/all?lang=RU"
THREAD_URL = BASE_URL + "/messaging-center/all/{thread}?lang=RU"
RECON_DIR = BASE_DIR / "recon" / "inbox"
# Our own account in the messaging center. Messages are told apart by the member id, never
# by the display name (anyone can call themselves "Nikita Nakonechnyi").
OWN_NAME = "Nikita Nakonechnyi"
OWN_MEMBER_ID = "OYYV6RSPIBYTMEVJDKSDWOFYIFF5S3I"


def is_own(member_id: str | None) -> bool:
    """True for our account: sender ids look like user-<id>, recipients like mailrecipient-<id>."""
    return bool(member_id) and member_id.rsplit("-", 1)[-1] == OWN_MEMBER_ID

# Since 2026-12 MyHeritage serves the inbox at /messaging-center (the old /inbox redirects
# there). The page loads its data from two GraphQL calls, verified live 2026-12-13:
#   fetch_mail_threads   -> data.mailbox.mailthreads.data[]: id "mailthread-<n>", subject,
#                           read, last_message {body, time}, recipients[{name}]
#   fetch_thread_messages-> data.mail_thread.mail_messages.data[]: body, time, sender{name}
# Opening a thread also fires update_thread_status (read=true). See wiki/concepts/inbox.md.
_THREADS_API = "fetch_mail_threads"
_MESSAGES_API = "fetch_thread_messages"


def thread_key(href: str) -> str:
    """Stable id for a thread: mailthread-<n> from an id or URL, else a hash of the URL."""
    m = re.search(r"mailthread-\d+", href)
    if m:
        return m.group(0)
    base = re.sub(r"[?&](lang|utm_[a-z]+)=[^&#]*", "", href)
    return hashlib.sha1(base.encode()).hexdigest()[:16]


def parse_threads(body: str) -> list[dict]:
    """Thread list from a fetch_mail_threads response body."""
    data = json.loads(body)["data"]["mailbox"]["mailthreads"]["data"]
    out = []
    for t in data:
        last = t.get("last_message") or {}
        others = [r.get("name") or "(deleted member)" for r in t.get("recipients") or [] if not is_own(r.get("id"))]
        out.append({
            "thread": t["id"], "href": THREAD_URL.format(thread=t["id"]),
            "subject": t.get("subject") or "", "unread": not t.get("read", True),
            "with": ", ".join(others), "last_time": last.get("time", ""),
            "text": f"{', '.join(others)}\n{t.get('subject') or ''}\n{last.get('body', '')}",
            # A thread changes when its last message changes.
            "preview_hash": text_hash(last.get("time", "") + (last.get("body") or "")),
        })
    return out


def parse_messages(body: str) -> list[dict]:
    """Messages of one thread from a fetch_thread_messages response body, oldest first."""
    data = json.loads(body)["data"]["mail_thread"]["mail_messages"]["data"]
    out = []
    for m in data:
        sender = m.get("sender") or {}
        out.append({"time": m.get("time", ""), "sender": sender.get("name") or "(deleted member)",
                    "mine": is_own(sender.get("id")), "body": m.get("body") or ""})
    return out


def transcript(messages: list[dict]) -> str:
    return "\n\n".join(f"[{m['time'][:10]}] {m['sender']}:\n{m['body']}" for m in messages)


def text_hash(text: str) -> str:
    return hashlib.sha1(re.sub(r"\s+", " ", text).strip().encode()).hexdigest()[:16]


def load_seen(path: Path = INBOX_FILE) -> dict[str, str]:
    """thread_key -> text hash of the last saved version of that thread."""
    seen: dict[str, str] = {}
    if not path.exists():
        return seen
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue
        seen[rec["thread"]] = rec["hash"]
    return seen


def pick_threads(threads: list[dict], seen: dict[str, str], limit: int) -> list[dict]:
    """New or changed threads first (preview text differs from what we saved), unread first."""
    fresh = []
    for t in threads:
        key = t.get("thread") or thread_key(t["href"])
        if key in seen and seen[key] == t.get("preview_hash"):
            continue
        fresh.append({**t, "thread": key})
    fresh.sort(key=lambda t: not t.get("unread"))
    return fresh[:limit]


def _append(rec: dict, path: Path = INBOX_FILE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


async def _save_recon(page: Page, tag: str, responses: list[dict]) -> None:
    RECON_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")  # noqa: DTZ005 (local file names)
    (RECON_DIR / f"{stamp}_{tag}.html").write_text(await page.content(), encoding="utf-8")
    (RECON_DIR / f"{stamp}_{tag}.txt").write_text(
        f"{page.url}\n\n" + await page.evaluate("() => document.body.innerText || ''"), encoding="utf-8")
    if responses:
        (RECON_DIR / f"{stamp}_{tag}_xhr.json").write_text(
            json.dumps(responses, ensure_ascii=False, indent=1), encoding="utf-8")
    logger.info(f"  [inbox] recon saved to {RECON_DIR}/{stamp}_{tag}.*")


async def _sleep(lo: float, hi: float) -> None:
    await asyncio.sleep(random.uniform(lo, hi))


async def _wait_for(responses: list[dict], api: str, start: int, timeout_s: float = 20) -> dict | None:
    """The first captured response of this API that arrived after index start."""
    for _ in range(int(timeout_s * 2)):
        for r in responses[start:]:
            if api in r["url"]:
                return r
        await asyncio.sleep(0.5)
    return None


async def run_inbox_session(page: Page, max_threads: int = INBOX_MAX_THREADS, recon: bool = False) -> dict:
    """Read new or changed threads into data/inbox.jsonl. Never sends anything.

    Side effect: opening a thread marks it read on MyHeritage (the site does this itself).
    """
    summary = {"threads_listed": 0, "threads_read": 0, "new_messages": 0, "aborted": None}
    responses: list[dict] = []

    async def _on_response(resp) -> None:
        if _THREADS_API not in resp.url and _MESSAGES_API not in resp.url:
            return
        try:
            responses.append({"url": resp.url, "body": await resp.text()})
        except Exception as e:  # noqa: BLE001 (best effort)
            logger.debug(f"  [inbox] could not read response body: {e!r}")

    page.on("response", _on_response)
    try:
        logger.info("[inbox] Opening the MyHeritage messaging center (read only)…")
        try:
            await page.goto(INBOX_URL, wait_until="domcontentloaded", timeout=45000)
        except PWTimeoutError:
            logger.warning("[inbox] inbox page did not load in 45 s — skipping this session")
            summary["aborted"] = "timeout"
            return summary
        listing = await _wait_for(responses, _THREADS_API, 0)
        await _sleep(3, 6)

        if await page.evaluate(_IS_BOT_CHALLENGE):
            # Same token the runner greps for: it then pauses 6 h (docs/RULES.md §3.3).
            logger.error(f"[inbox] Bot challenge on the inbox (captcha): {page.url}")
            summary["aborted"] = "captcha"
            return summary
        if listing is None:
            logger.warning(f"[inbox] no thread list loaded at {page.url} — saving recon, reading nothing")
            await _save_recon(page, "no_list", responses)
            summary["aborted"] = "no_list"
            return summary

        threads = parse_threads(listing["body"])
        summary["threads_listed"] = len(threads)
        logger.info(f"[inbox] {len(threads)} thread(s) on the list page")
        if recon:
            await _save_recon(page, "list", responses)

        todo = pick_threads(threads, load_seen(), max_threads)
        logger.info(f"[inbox] {len(todo)} new or changed thread(s) to read (cap {max_threads})")

        for t in todo:
            await _sleep(8, 18)
            start = len(responses)
            try:
                await page.goto(t["href"], wait_until="domcontentloaded", timeout=45000)
            except PWTimeoutError:
                logger.warning(f"[inbox] thread did not load: {t['href']}")
                continue
            got = await _wait_for(responses, _MESSAGES_API, start)
            if await page.evaluate(_IS_BOT_CHALLENGE):
                logger.error(f"[inbox] Bot challenge on a thread page (captcha): {page.url}")
                summary["aborted"] = "captcha"
                break
            if got is None:
                # Seen 2026-12-14: old threads (2025 and earlier) open by URL without the
                # messages call, even after a reload. Remember them with their current
                # preview so they are not retried every session; a new message changes the
                # preview and they are tried again.
                logger.warning(f"[inbox] no messages loaded for {t['thread']}")
                _append({"ts": datetime.now(timezone.utc).isoformat(), "thread": t["thread"],
                         "url": t["href"], "preview": t["text"], "hash": t["preview_hash"],
                         "messages": [], "unreadable": True, "last_from_me": True, "text": ""})
                continue
            msgs = parse_messages(got["body"])
            summary["threads_read"] += 1
            last_from_me = bool(msgs) and msgs[-1]["mine"]
            _append({
                "ts": datetime.now(UTC).isoformat(),
                "thread": t["thread"], "url": t["href"], "unread": bool(t.get("unread")),
                "preview": t["text"], "subject": t.get("subject", ""), "with": t.get("with", ""),
                # Matches the list preview, so an unchanged thread is skipped next time.
                "hash": t["preview_hash"],
                "messages": msgs, "last_from_me": last_from_me,
                "text": transcript(msgs),
            })
            if not last_from_me:
                summary["new_messages"] += 1
        logger.info(f"[inbox] read {summary['threads_read']} thread(s), saved to {INBOX_FILE}")
        return summary
    finally:
        page.remove_listener("response", _on_response)
