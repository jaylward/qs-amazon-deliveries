# qs-amazon-deliveries Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** An Omarchy bar widget that lists Amazon UK parcels on their way. It works them out from the status emails in John's IONOS mailbox, read-only.

**Architecture:** This follows qs-gcal-clock exactly. A single-file Python helper, `bin/amazon-helper`, does the IMAP, parsing and merging, and prints one JSON object per command. `DeliveriesData.qml` runs it on a timer. `BarWidget.qml` shows the icon and count, and `Panel.qml` shows the grouped list. Pure display logic lives in `DeliveriesModel.js` so that it can be unit-tested in Node.

**Tech Stack:** Python 3 standard library (`imaplib`, `email`, `html.parser`, `re`, `json`) · `secret-tool` (libsecret) · Quickshell QML using the `qs.Commons` / `qs.Ui` Omarchy shell modules · Node for the JS tests.

**Spec:** `docs/superpowers/specs/2026-12-09-amazon-deliveries-design.md`

**Reference repo:** `jaylward/qs-gcal-clock`. Copy its structure, manifest shape, `ShellIpc`, panel injection, `Process`/`StdioCollector` pattern, keyring helpers and test style.

## Global Constraints

- Plugin id `io.github.jaylward.qs-amazon-deliveries`; repo `jaylward/qs-amazon-deliveries`; author "John Aylward"; MIT licence; target Omarchy 4.5/4.6+; must pass Omarchy Plugin Marketplace validation.
- IMAP: `imap.ionos.co.uk:993` over SSL/TLS. The login is the full email address and the mailbox password.
- The password is kept only in the keyring: `secret-tool` service `qs-amazon-deliveries`, account `<email>`. It never goes into a file, a log or an error message.
- The mailbox is never changed. Use `select("INBOX", readonly=True)` (EXAMINE) and fetch with `BODY.PEEK[]` only. Never call STORE, COPY, MOVE, EXPUNGE, or an APPEND.
- Python standard library only; nothing to pip-install.
- Defaults: poll every 15 minutes; look back 30 days; Delivered items kept for 24 hours; a parcel is dropped 30 days after its last email.
- Group order in the dropdown: Out for delivery → Dispatched → Ordered → Delivered.
- Cache: `$XDG_CACHE_HOME/qs-amazon-deliveries/last.json` (default `~/.cache/...`), file mode 0600.

## Review Focus

1. **An email format nobody has seen yet**, for example a multi-item subject (`Ordered: ‘X’ and 2 more items`), a cancellation, or a refund. It should be skipped or shown with its subject title, and must never crash the run or hide the other parcels. *Test in Task 1.*
2. **Dates across the year end.** "Arriving 2 January" sent on 30 Dec 2026 means 2 Jan 2027. A weekday name always means the next occurrence on or after the send date. *Test in Task 2.*
3. **Emails arriving or being processed out of order**, such as Delivered before Dispatched in the fetch. The highest stage wins, not the last email processed. *Test in Task 3.*
4. **The same item title on two different orders.** These are two parcels, never merged. *Test in Task 3.*
5. **Wrong password, or offline at login or after resume.** The helper reports a stable error code, and the panel keeps showing the cached list dimmed with a warning. *Test in Task 4; checked by hand in Task 6.*

---

### Task 0: Real email fixtures (done)

The four real emails are in `tests/fixtures/` as `ordered.eml`, `dispatched.eml`, `out_for_delivery.eml` and `delivered.eml`.

They showed the following, which Task 1 relies on:
- **Every email has a clean `text/plain` part. Parse that, not the HTML.** The HTML wraps every link in an `amazon.co.uk/gp/r.html?...&U=` redirect, and its order number is prefixed with an invisible U+202B character. The plain part has neither problem.
- **In the plain part:**
  - The order number is on the line after `Order #`.
  - The link is on the line after `Track package` (Dispatched, Out for delivery and Delivered) or after `View or edit order` (Ordered).
  - The full item name is on the first line starting with `* `. This is true of Delivered too: the earlier PDF view hid it.
  - The arrival phrase is the line starting with `Arriving` or `Delivered`.
- **Track package links carry `shipmentId=…`**, which identifies the physical parcel. Ordered emails have none.

### Task 1: Parse one email

**Files:**
- Create: `bin/amazon-helper` (executable, `#!/usr/bin/env python3`, module docstring listing its commands, in the same style as gcal-helper)
- Test: `tests/test_helper.py` (load the helper with `SourceFileLoader`, as in gcal-clock)

**Interfaces:**
- Produces: `parse_message(raw: bytes) -> dict | None`. It returns
  `{"stage": "ordered"|"dispatched"|"out_for_delivery"|"delivered", "title": str, "fullTitle": str, "order": str, "shipment": str, "sent": datetime (aware, from the Date header), "arrival": str (the raw "Arriving …"/"Delivered …" line, or ""), "url": str}`, or `None` when the email isn't one of the four kinds.
- **Stage** comes from the subject prefix: `Ordered:`, `Dispatched:`, `Out for delivery:` or `Delivered:`. The sender must end in `@amazon.co.uk`.
- **`title`** is the subject text after the prefix, with the curly quotes (`‘’`) stripped and Amazon's `...` kept. It is shown in the dropdown.
- **`fullTitle`** is the first `* ` line of the plain part, or `""` if there isn't one. It is shown in the tooltip.
- **Order number** matches `\d{3}-\d{7}-\d{7}`. Strip U+202A–U+202E first.
- **`url`** is the line after `Track package` or `View or edit order`, or `""`.
- **`shipment`** is the `shipmentId` query value of `url`, or `""`.
- **Body source:** the `text/plain` part via `email.policy.default` and `get_body(("plain",))`. Fall back to the HTML part with tags stripped only when there's no plain part.

- [ ] **Step 1: Write failing tests.**
  - `test_parse_ordered` expects:
    - stage `ordered`;
    - title `Dryzone Silicone Sealant...`;
    - fullTitle starting `Dryzone Silicone Sealant White Anti Mould (310ml)`;
    - order `202-1111111-1111111`;
    - arrival `Arriving tomorrow`;
    - url `https://www.amazon.co.uk/your-orders/order-details?orderID=202-1111111-1111111&ref_=p_btn_fed_veo`;
    - shipment `""`.
  - `test_parse_dispatched`: order `202-2222222-2222222`, shipment `SHIPAAAA1`.
  - `test_parse_out_for_delivery`: order `202-3333333-3333333`, shipment `SHIPBBBB2`, arrival `Arriving today 1:15 pm - 4:15 pm`.
  - `test_parse_delivered`: the same order and shipment, arrival `Delivered today`, fullTitle starting `Status 6-Inch White Bayonet (B22)`.
  - `test_parse_ignores_non_amazon`: a spoofed sender gives `None`.
  - `test_parse_odd_subject`: `Ordered: ‘Glass paint’ and 2 more items` gives title `Glass paint and 2 more items`, with no crash.
  - A body with no order number gives `None`.
  - `test_parse_html_only`: the delivered fixture with its plain part removed still gives the order number, with no U+202B in it.
- [ ] **Step 2:** Run `python3 tests/test_helper.py`. Expected: FAIL.
- [ ] **Step 3: Implement `parse_message`** using a line scan of the plain part, as set out under Interfaces.
- [ ] **Step 4:** Run the tests. Expected: PASS.
- [ ] **Step 5:** Commit: `feat: parse Amazon UK status emails`.

### Task 2: Resolve arrival phrases to dates

**Files:** Modify `bin/amazon-helper`; Test `tests/test_helper.py`

**Interfaces:**
- Produces: `resolve_arrival(phrase: str, sent: datetime) -> dict`, returning `{"date": "YYYY-MM-DD" | "", "dateEnd": "YYYY-MM-DD" | "", "window": "13:15–16:15" | ""}`. Dates are in Europe/London local time (`zoneinfo`).

- [ ] **Step 1: Write failing tests**, each with `sent` = 9 Dec 2026 17:18 London unless stated:
  - `Arriving tomorrow` → date `2026-12-10`
  - `Arriving today 1:15 pm - 4:15 pm` (sent 30 Nov 10:32) → `2026-11-30`, window `13:15–16:15`
  - `Arriving Friday` → `2026-12-11`
  - `Arriving 12 December` → `2026-12-12`
  - `Arriving 12 Dec - 15 Dec` → date `2026-12-12`, dateEnd `2026-12-15`
  - `Arriving 2 January` (sent 30 Dec 2026) → `2027-01-02`
  - `Delivered today` (sent 30 Nov) → `2026-11-30`
  - `Something new` → all `""`
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3: Implement.** Use one regex per phrase form. A day/month with no year takes the send year, or the next year if that date is more than 7 days before the send date.
- [ ] **Step 4:** Run. Expected: PASS.
- [ ] **Step 5:** Commit: `feat: resolve Amazon arrival phrases`.

### Task 3: Merge emails into parcels

**Files:** Modify `bin/amazon-helper`; Test `tests/test_helper.py`

**Interfaces:**
- Consumes: the `parse_message` output, and `resolve_arrival`.
- Produces: `build_parcels(messages: list[dict], now: datetime) -> list[dict]`. Each parcel is
  `{"key": order+"|"+shipment, "stage", "title", "fullTitle", "order", "date", "dateEnd", "window", "deliveredAt": ISO | "", "url", "lastEmailAt": ISO}`.
  The list is sorted by stage order (out_for_delivery, dispatched, ordered, delivered), then by `date` ascending, with empty dates last.
- Rules:
  - A parcel is keyed by order + shipmentId.
  - An Ordered email (which has no shipment) makes an `order|` parcel. That parcel is shown only while its order has no shipment parcel yet, so a split order shows one row per real parcel.
  - The highest stage rank wins. Within the same stage, the newest `sent` wins.
  - The URL is the newest non-empty URL. If there is none, use `https://www.amazon.co.uk/gp/your-account/order-details?orderID=<order>`.
  - `deliveredAt` is the Delivered email's `sent`.
  - Drop Delivered parcels whose `deliveredAt` is more than 24 hours before `now`, and any parcel whose `lastEmailAt` is more than 30 days before `now`.

- [ ] **Step 1: Write failing tests:**
  - `test_merge_progresses_stage`: the four fixtures in shuffled order give one parcel for order `202-3333333-3333333` with stage `delivered`, plus the separate Dryzone and Zayejod parcels.
  - `test_delivered_out_of_order` (Review Focus 3).
  - `test_same_title_two_orders` gives 2 parcels (Review Focus 4).
  - `test_split_order`: one Ordered email plus Dispatched emails for 2 shipmentIds on the same order gives 2 parcels and no `ordered` row.
  - `test_delivered_expires_after_24h`.
  - `test_old_parcel_dropped_after_30_days`.
  - `test_sort_order`.
  - `test_fallback_url`.
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3: Implement `build_parcels`.**
- [ ] **Step 4:** Run. Expected: PASS.
- [ ] **Step 5:** Commit: `feat: merge status emails into parcels`.

### Task 4: IMAP, keyring, cache and commands

**Files:** Modify `bin/amazon-helper`; Test `tests/test_helper.py`

**Interfaces:**
- Produces the CLI. Every command prints one JSON line, `{"ok": true, ...}` or `{"ok": false, "error": code, "message": sentence}`.
  - `fetch --email E [--host H] [--days N]`: answers `{"ok": true, "updated": ISO, "account": E, "parcels": [...]}` and writes the cache.
  - `cached`: the last cache, with `"stale": true` added, or `{"ok": false, "error": "no_cache"}`.
  - `status --email E`: answers `{"ok": true, "state": "ready" | "no_password"}`.
- Error codes: `no_password`, `login_failed`, `offline`, `internal`. The message never contains the password.
- Internals: `_secret_tool()` and `read_password(email)` copy gcal-helper's keyring helpers (secret-tool only, with no file fallback, as the spec requires). `connect(host) -> imaplib.IMAP4_SSL` is the seam the tests replace. The search is `SINCE <dd-Mon-yyyy> FROM "amazon.co.uk"`, then `fetch(ids, "(BODY.PEEK[])")` in batches of 50. The cache is written atomically (write to a temporary file, then rename) with mode 0600.

- [ ] **Step 1: Write failing tests**, using a `FakeIMAP` class that records its calls and serves the fixtures:
  - `test_fetch_is_read_only` asserts `select` was called with `readonly=True`, every fetch spec contains `BODY.PEEK[`, and none of `store`, `copy`, `expunge` or `append` were called.
  - `test_fetch_outputs_parcels_and_cache`.
  - `test_no_password` (with `read_password` returning `None`) gives `no_password`.
  - `test_login_failed` (FakeIMAP raises `imaplib.IMAP4.error`) gives `login_failed`, and the message doesn't contain the fake password.
  - `test_offline` (`OSError` on connect) gives `offline`.
  - `test_cached_marks_stale`.
  - `test_cache_file_mode_0600`.
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3: Implement the commands and `main()`.**
- [ ] **Step 4:** Run. Expected: PASS.
- [ ] **Step 5: Manual check on the laptop.** Run `secret-tool store --label="qs-amazon-deliveries" service qs-amazon-deliveries account customer@example.com`, then `bin/amazon-helper fetch --email customer@example.com`. Expected: JSON listing the live parcels, and the same emails still unread in webmail.
- [ ] **Step 6:** Commit: `feat: read-only IMAP fetch with keyring and cache`.

### Task 5: Display model and QML widget

**Files:**
- Create: `DeliveriesModel.js` (`.pragma library`), `DeliveriesData.qml`, `BarWidget.qml`, `Panel.qml`
- Test: `tests/model.test.js` (same harness as gcal-clock's `agenda.test.js`)

**Interfaces:**
- Consumes: the helper's JSON from Task 4.
- Produces, in `DeliveriesModel.js`:
  - `groups(parcels) -> [{stage, label, items}]`. Labels are "Out for delivery", "Dispatched", "Ordered" and "Delivered"; empty groups are left out.
  - `countOnTheWay(parcels) -> int`, counting everything that isn't delivered.
  - `rowLabel(parcel, nowMs) -> string`. A window gives `13:15–16:15`. Today gives `Today`, tomorrow gives `Tomorrow`, and other dates give `Thu 10 Dec`. A range gives `12–15 Dec`. Delivered gives `Today 14:31`, or `Yesterday 14:31` within the 24 hours. No date gives `""`.
- `DeliveriesData.qml` copies `CalendarData.qml`'s pattern. It runs `cached` at start, then `status`, then `fetch` on a `Timer` every `refreshMinutes`, and also on resume. It exposes `status` ("loading" | "no_password" | "ready" | "error"), `stale`, `errorCode`, `parcels` and `updated`.
- `BarWidget.qml` copies the gcal-clock popup contract (`open`/`close`/`opened`, `injectPanel`, `ShellIpc` target `io.github.jaylward.qs-amazon-deliveries` with `refresh`/`toggle`/`open`/`close`). It shows a parcel glyph with the count. When the count is 0 the glyph is dimmed with no number. A warning badge appears when `errorCode` isn't empty, and the tooltip explains it.
- `Panel.qml` shows the groups. A row shows the title (elided), with `rowLabel` right-aligned. Clicking a row runs `xdg-open <url>`. The footer reads "Last checked HH:MM" with a refresh button. In the `no_password` state the panel shows the `secret-tool store …` command with a copy button. When stale, the list is dimmed and the error message is shown.

- [ ] **Step 1: Write failing JS tests** for `groups` (order and empty-group removal), `countOnTheWay`, and each `rowLabel` case above, with `TZ=Europe/London`.
- [ ] **Step 2:** Run `node tests/model.test.js`. Expected: FAIL.
- [ ] **Step 3: Implement `DeliveriesModel.js`.** Run again. Expected: PASS.
- [ ] **Step 4: Write the three QML files** to the interfaces above, styled with `Style`/`WidgetButton`/`Panel` from `qs.Ui` as gcal-clock does.
- [ ] **Step 5: Manual check.** Install locally (see Task 6) and confirm:
  - the bar shows the count;
  - the dropdown groups and labels match the spec's sketch;
  - clicking a row opens Amazon;
  - with Wi-Fi off the list stays and is dimmed, with the warning shown;
  - after a suspend and resume it refreshes.
- [ ] **Step 6:** Commit: `feat: bar widget and deliveries panel`.

### Task 6: Manifest, README and release

**Files:** Create `manifest.json`, `README.md`, `LICENSE` (MIT, John Aylward), `.gitignore` (copy from gcal-clock) and `preview.png`.

- `manifest.json` follows gcal-clock's shape: `schemaVersion` 1; id from Global Constraints; name "Amazon Deliveries"; version `1.0.0`; kinds `["bar-widget"]`; entry `BarWidget.qml`; category "Status"; `defaultSection` "right".
  - Description: "Your Amazon UK parcels on their way, read from your order emails. Read-only."
  - Settings schema: `email` (string, default `""`), `imapHost` (string, default `imap.ionos.co.uk`), `refreshMinutes` (integer 5–120, default 15), `lookbackDays` (integer 7–90, default 30).
- README sections: Install · Connect your mailbox (the `secret-tool store …` line; IONOS settings; a note that any IMAP mailbox works by changing `imapHost`) · Settings · How it works (read-only: EXAMINE + PEEK) · Tests (`python3 tests/test_helper.py`, `TZ=Europe/London node tests/model.test.js`).

- [ ] **Step 1:** Write the files.
- [ ] **Step 2:** Run the Omarchy marketplace validation, the same way it was run for gcal-clock. Expected: no errors.
- [ ] **Step 3:** Run both test suites. Expected: all pass.
- [ ] **Step 4:** Commit `chore: manifest, README and licence`, create `jaylward/qs-amazon-deliveries` on GitHub and push.
