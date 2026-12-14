---
type: concept
created: 2026-06-23
updated: 2026-11-27
sources: [agent-briefing, live-probe-2026-06-23, postmortem-2026-06-26, live-recon-2026-06-27, live-recon-2026-07-17, live-recon-2026-09-10, live-probe-2026-10-13]
confidence: high
status: active
relates_to: [smart-matches, record-matches, data-extraction, match-evaluation]
staleness_window: 30d
tags: [selectors, verified]
---

# Concept: MyHeritage CSS Selectors

> **CONFIDENCE: HIGH** — verified via live probes on 2026-06-23 with full Playwright session.
> **STALENESS**: 30 days — MyHeritage updates their UI regularly.

## Verified selectors (2026-06-23)

### Matches-by-people page
URL: `/discovery-hub/{TREE_ID}/matches-by-people?matchType=2&matchStatus=32&lang=RU`

| Element | Selector | Notes |
|---------|----------|-------|
| Person links | `a[href*="matches-for-person"]` | Each link has `personId` in href |
| Match count text | `card.innerText` matching `/Просмотрите\s+(\d+)\s+совпадени/` | Text inside card container |
| Person name | `[class*="person_name"],[class*="fullname"],[class*="title"]` | Walk up from link |

### Matches-for-person page
URL: `/discovery-hub/{TREE_ID}/matches-for-person/{personId}?matchType=2&matchStatus=32&lang=RU`

| Element | Selector | Notes |
|---------|----------|-------|
| Match links | `a[href*="match-compare"]` | Each href has full match ID |
| Person info | `.innerText` of card | "НОВОЕ" prefix on new fields |

### Record Matches list (live probe 2026-10-13)

`matchType` is a filter, not a page: **1 = "Все совпадения"** (smart + record, 14,496 people),
**2 = Smart Matches** (14,184 people), **4 = Record Matches** (10,213 people, 155,358 matches).
The filter tabs "Все совпадения / Record Matches / Smart Matches" switch it. People list and
`a[href*="matches-for-person"]` links work the same with `matchType=4`.

On a record person page there is **no `match-compare` link**. The "Просмотреть совпадение"
button (`a[data-automations="review_match_button"]`, inside `mh-dropdown-button` with
`ng-switch-when="record_match"`) points to a record viewer:
`/research/collection-<id>/<slug>?action=showRecord&itemId=<n>&indId=individual-<TREE>-<personId>`.
`/record-matches` returns "Страница не найдена".

### Record viewer + record wizard (live probe + pilot 2026-10-13)

The record viewer (`action=showRecord`) uses the same Angular controls as a compare page, so
`process_one_match` handles it when given the viewer URL:

| Element | Selector | Notes |
|---------|----------|-------|
| Confirm | `a[data-automations="real_confirm_extract_button"]`, ng-click `vm.invokeAction(vm.actionButtons[0].action, $event)`, text `Подтвердить совпадение` | Leads to `showExtractWizard` |
| Save text only | `[data-automations="save_to_tree_button"]` "Сохранить в Вашем дереве" | Not used |
| Extract link | `a.extract_record` "Извлечь информацию в своё дерево", href `action=showExtractWizard` | Used for already-confirmed records |
| Reject | ng-click `vm.reject()` "отклоните его" | NEVER call |
| Confirmed marker | body text `Данное совпадение подтверждено.` + `Отменить подтверждение` | `_IS_CONFIRMED` matches it |

The record wizard differs from the tree wizard: **no checkboxes**. Each value is an editable
row (`ng-click="enterEditMode();"`), the source citation is a toggle
(`copySourceCitation = !copySourceCitation`), and a hidden `extract_record_row_copied_all_sign`
turns on with one click. Save is `id="saveButton"` (`saveAndNavigateTo(true)`), which returns to
the record viewer. The only `uploadPhoto()` target is the record scan, so photo transfer is
skipped for records. Records from a family-tree collection (for example Geni) show the tree
style "Извлечь всю информацию" wizard instead.

### Match-compare page (Smart Match)
URL: `/discovery-hub/{TREE_ID}/match-compare/{matchId}?lang=RU`

| Element | Selector/trigger | Notes |
|---------|----------|-------|
| Confirm button | `ng-click="vm.invokeAction(vm.actionButtons[0].action, $event)"` text=`Подтвердить совпадение` | Angular — use `triggerHandler('click')` |
| Save in tree | `ng-click="vm.invokeAction(item.action, $event)"` text starts `Сохранить в Вашем дереве` | Saves TEXT only, no photos |
| Reject | `ng-click="vm.rejectMatch()"` | NEVER call this |
| Photo circles | `ng-click="uploadPhoto()"` | 15-35 per page, transfers photo from match |
| Already confirmed | body text includes `подтверждено` | Skip check before confirm |

**After clicking "Подтвердить совпадение":** page navigates to `showExtractWizard` URL (15s+ wait needed for Angular render).

### Match-compare page — pre-confirm relatives comparison (2026-09-10)

Live recon (see wiki/log.md 2026-09-10) found that the compare page renders a full
per-relative comparison **before** the Confirm button is ever clicked — the
`.compare_trees` visual widget is a zoomable canvas-like tree diagram (not worth
scraping), but a separate, plain-DOM "Родственники" section right below it lists
every relative slot as clean, readable elements:

| Element | Selector | Notes |
|---------|----------|-------|
| One relative row | `.compare_item[data-automations="individual_row"]` | One per relative slot |
| Existing tree person's side | `.individual` within a row | Empty (`<!---->`) if no existing match |
| No-existing-match marker | `.individual .missing_relative` present | `relativeData.relative` was falsy |
| Existing person's name | `.individual .individual_name` (`bdi`) | Only present when not missing |
| Source's proposed person's side | `.other_individual` within a row | Always present when the row exists |
| Source's proposed name | `.other_individual .individual_name` (`bdi`) | |
| "New info" badge | `.label.relative` text `Новая информация` | Shown when `relativeData.status === 'new'` |

Verified live across 15 pending (unconfirmed) matches: a person with an existing
name in `.individual` (not `missing_relative`) that clearly differs from the
source's `.other_individual` name is a genuine conflict signal, visible **before**
confirming — see [match-evaluation](match-evaluation.md) for how this is now used
to skip a match entirely instead of confirming first and discovering the
mismatch only in the post-confirm wizard.

**Facts inside a row (2026-10-12):** each side's `innerText` carries the relative's
relation and, when known, `Рожден(а) в YYYY - place` and `Умер(ла) в YYYY - place`.
`_COMPARE_RELATIVES` parses the four years (`mineBorn/theirsBorn/mineDied/theirsDied`);
`_pre_confirm_year_conflicts()` flags a pair when both sides state the same fact and
the years differ by more than 5. The page also has a main-person fact table (birth,
death, residence, burial) for both trees; no match-confidence percentage exists.

### Wizard page (showExtractWizard)
URL: `/research/collection-1/семейные-деревья-myheritage?action=showExtractWizard&itemId=...&indId=...&s=...`

| Element | Selector | Notes |
|---------|----------|-------|
| Extract all (family) | `ng-click="extractAllInfoFromAllPeople()"` class=`extract_record_row_copied_all_from_all` | Main extraction — ALL people in family |
| Extract-all toggle | class contains `copied_all_from_all_true` when active | Verify after click |
| Expand more relatives | Text starts `Извлечь информацию еще об N родственниках` | Optional deeper extraction |
| Save (Smart Match) | `id="saveButton"` text=`Сохранить в дерево` | Final save |
| Save (Record Match) | `ng-click="saveAndNavigateTo(false)"` text=`Сохранить в дерево` | Record Match alternative |
| Photo containers | `[class*="individual_photo_container"]` | 10-15 per person in family |
| Photo upload circles | `ng-click="uploadPhoto()"` | 35+ on wizard — trigger to import photo |
| Field copy buttons | `[class*="extract_record_row_copy_button_copied"]` | Count = number of copied fields |
| Single-field sign | `[class*="extract_record_row_copied_all_sign"]` | Shown when only 1 field exists |

**ng-click response pattern**: Always use `window.angular.element(el).triggerHandler('click')` — native `.click()` and `dispatchEvent` don't update Angular model state.

> ✅ **RESOLVED (2026-06-27, live recon): the extract-all selectors are NOT stale.**
> Live headless probes confirmed the documented controls render correctly — real wizards
> show the `Извлечь всю информацию` text node, 46-54 field checkboxes, and a working
> `saveButton`. The 751 "saveButton not found" failures were never a selector problem:
> `_CLICK_EXTRACT_ALL` returned `{clicked: None}` because the WAF served a **reCAPTCHA
> bot-challenge in place of the wizard** (see "Bot-challenge interstitial" below). The agent
> now polls for the control before reading, and classifies a challenge as `blocked` (abort +
> back off) instead of pressing on to a doomed save. See
> [session-economics](session-economics.md) for the corrected root-cause analysis.

### Bot-challenge interstitial (reCAPTCHA Enterprise) — 2026-06-27

When MyHeritage FraudProtection flags the session it serves a Google reCAPTCHA Enterprise
challenge **in place of** the requested page — as **HTTP 200**, not a 4xx/5xx, which is why
log greps for `429|503|captcha` never caught it. This is the real cause of the old
"saveButton not found" mass failures.

| Signal | Value on a challenge page |
|--------|---------------------------|
| Challenge iframe | `iframe[src*="recaptcha-challenge.php"]` (`/FP/recaptcha-challenge.php`) |
| Body text (RU) | `возможно, Вы - робот … докажите, что Вы человек` |
| Body length | ~578 chars (real wizard: 17k-33k) |
| Angular app | absent (`[ng-app]`/`[ng-controller]` count = 0) |
| Page title | generic `Nakonechnyi Web Site - MyHeritage` |

Detection lives in `_IS_BOT_CHALLENGE` (`browser/smart_matches.py`): the
`recaptcha-challenge.php` iframe, OR a <3000-char body containing the "Вы человек / докажите"
/ "prove you are human" phrases. A reload does **not** clear it; nor does a 25s backoff +
re-nav within the same session. The agent treats it as a **circuit breaker** — status
`blocked`, abort the session, emit a `captcha` log token so the auto-runner applies its long
backoff. **Do not click "Продолжить" / attempt the checkbox** — backing off is the safe
response.

### Second WAF vendor: Imperva Incapsula — 2026-07-17

Live recon during a session that showed 0 OK / 84+ SKIP across 7 different people (every
single match "wizard-empty") found a **second, distinct** bot-challenge, served by **Imperva
Incapsula**, not Google reCAPTCHA:

| Signal | Value |
|--------|-------|
| Challenge iframe | `iframe[src*="_Incapsula_Resource"]` (query params `SWUDNSAI`, `incident_id`, `cinfo`, `rpinfo`) |
| Body text | **empty** (0 chars) |
| HTML length | ~886 bytes |
| Angular app | absent (0 `[ng-app]`/`[ng-controller]` nodes) |
| URL | still the real `showExtractWizard` URL — only the response body is swapped |

Neither the old recaptcha-iframe selector nor the "докажите, что Вы человек" body-text regex
matches this variant, so `_await_wizard_ready` fell through to `'empty'` (skip) instead of
`'challenge'` (blocked) — the confirm-then-fail-to-enrich bleed the original fix was meant to
prevent, except this time **the runner never backs off**, so it burns through every match for
every person in the session at 0% yield. Fixed by adding the Incapsula iframe selector to
`_IS_BOT_CHALLENGE` (`browser/smart_matches.py`) — same circuit-breaker path as the reCAPTCHA
case. Verified live: a fresh confirmed match now returns `status: 'blocked'` immediately
instead of `'empty'` after the 10s poll.

**Takeaway**: MyHeritage's FraudProtection appears to rotate between at least two WAF
vendors. Any future "wizard-empty at scale, 0% success across multiple people" symptom should
be treated as a probable **third undetected challenge variant** — probe live with a fresh
unconfirmed match, dump `iframe` src list + body length + HTML length, and extend
`_IS_BOT_CHALLENGE` rather than assuming it's a render race or a stale-list issue.

### Third variant: hCaptcha on the matches list — 2026-10-18

From 2026-10-16 20:11 every session died on `page.goto(matches-by-people, networkidle)` after
45 s. Live probe: the list URL redirects to `/family-sites/nakonechnyi/<site>?popup=4,...`,
title and body stay empty, and the only open request is an `newassets.hcaptcha.com` blob.
The runner saw a plain crash (exit 1), so it retried every 5 min for ~1.5 days (395 sessions)
instead of taking the 6 h WAF pause. Fix: `_IS_BOT_CHALLENGE` also matches
`iframe/script[src*="hcaptcha.com"]`, and `get_people_sorted_by_count` turns a list timeout
that left `discovery-hub` (or shows a challenge) into a `(captcha)` log line and an empty
list, so the runner backs off. A fresh login (`main.py --capture-session`) clears it if the
pause does not.

**Relatives expander (2026-10-12):** `Извлечь информацию еще об N родственниках` is a
toggle that stays in the DOM after a click. `_CLICK_MORE_RELATIVES` clicks each one
once, marking the element and its descendants with `data-mh-expanded` (a wrapper and a
nested element carry the same text; clicking both toggled it twice). A first loop
without the mark clicked one toggle 6 times. Checkbox `.checked` is NOT reliable
(Angular), so it reads 0; use the select-all class `copied_all_from_all_true`.

### Inbox (verified live) — 2026-12-13

The old `/inbox` redirects to `https://www.myheritage.com/messaging-center/all?lang=RU`.
A thread opens at `/messaging-center/all/mailthread-<n>`. The reader parses no HTML: it
takes the page's GraphQL responses.

| What | Where |
| --- | --- |
| Thread list | `web-family-graphql/fetch_mail_threads/` → `data.mailbox.mailthreads.data[]`: `id`, `subject`, `read`, `last_message{body,time}`, `recipients[{name}]` |
| Thread messages | `web-family-graphql/fetch_thread_messages/` → `data.mail_thread.mail_messages.data[]`: `body`, `time`, `sender{name}` |
| Marked read on open | `web-family-graphql/update_thread_status/` (the site fires it itself) |
| Reply box | `textarea[data-automations=thread_message_input_textarea]` |
| Send button | `button[data-automations=chat_input_button]` (class `disabled` while empty) |
| New thread | `button[data-automations=new_thread_button]` |

See [inbox](inbox.md).

### Success indicators

| State | Check |
|-------|-------|
| Match already confirmed | `document.body.innerText.includes('подтверждено')` |
| Extract-all toggled | `el.className.includes('copied_all_from_all_true')` |
| Wizard save complete | Page redirects to `match-compare/**#rm_*` |

### Infinite-scroll (matches-by-people)
- Scroll trigger: `window.scrollTo(0, document.body.scrollHeight)` + 3-5s wait
- Loads ~20 people per scroll round
- Stops when no new IDs appear (seen-set dedup)

## Key function names (Angular scope)
- `extractAllInfoFromAllPeople()` — extracts ALL fields for ALL people in wizard
- `uploadPhoto()` — imports one photo from matched tree to your tree
- `saveAndNavigateTo(false)` — saves and returns to match-compare (Record Match wizard)
- `vm.invokeAction(...)` — confirms/saves from match-compare page
- `vm.rejectMatch()` — **DO NOT CALL** — permanently rejects match

## Update procedure
1. Run a new probe against live pages
2. Update tables above with any changed selectors
3. Set `updated: <today>` in frontmatter
4. Run `/ship`

## Tree editing (verified live) — 2026-12-14

| Action | Where | Selectors |
| --- | --- | --- |
| Remove relationship | tree view `/family-trees/nakonechnyi/<site>?rootIndividualID=<id>&familyTreeID=5` → «Больше» → «Удалить связь» | radios `input[name=familyID]` (value `<fam>` or `<fam>_biological`), then kids radios `keepChildrenWithParentID`; OK = `.PK_popupFooterButton` «ОК» |
| Link existing person | «Больше» → «Установить связь» | `#radio_partner` / `#radio_parent` / `#radio_child`, `#OKBtn`, name field `#connectToName`, pick `#drop_text_<id>`, then `#mergeFamilies` (shared kids) or `#newFamily` |
| Add relative | `#left_panel_add` → card «Добавить партнера / дочь …» | `#firstName`, `#lastName`, `#gender[MFU]`, `#gdp_firstDateYear_birthDate`, `#birthPlace`, `#deceased`, `#gdp_firstDateYear_deathDate`, `#deathPlace`, `#burialPlace`, mother select `#parentOfChild`; save = «OK» |
| Delete person | «Больше» → «Удалить эту персону» | `#confirmDeleteYesButton` |
| Full edit page | `/FP/edit-profile.php?s=<site>&indID=<id>` | same field ids; save «Сохранить и закрыть» |

All clicks via JS (`el.click()`); the header overlay blocks normal clicks.
