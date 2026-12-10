# qs-amazon-deliveries: design

Date: 9 Dec 2026 · Author: John Aylward (jaylward) · Status: approved by John, 9 Dec 2026

## Intent

An Omarchy bar plugin that shows Amazon parcels on their way, so John can see at a glance what's arriving and when without opening Amazon. Amazon has no public tracking API for personal orders, so the plugin reads the status emails Amazon sends to customer@example.com (an IONOS mailbox).

## Goals

- A bar icon with a count of parcels on their way.
- A dropdown with a running list grouped by stage: Out for delivery → Dispatched → Ordered → Delivered.
- Each row shows the item title and the expected or actual delivery day (for Out for delivery, the time window Amazon gives, e.g. 13:15–16:15). Clicking a row opens the order's Amazon page.
- Updates every 15 minutes, and shows the last known list straight away at login.

## Non-goals

- Couriers or shops other than Amazon UK.
- Cancelling, returning or otherwise acting on orders.

## Anti-goals (failure even if it "works")

- **Changing the mailbox in any way.** It must not mark emails as read, move, label or delete anything. The mailbox is opened read-only and messages are fetched with peek, which leaves the read flag alone.
- **Storing the IONOS password in plain text**, whether in a config file, the repo or a log.
- **Being noisy when nothing's coming.** With no parcels on the way, the icon stays quiet.
- **Failing the Omarchy marketplace checks.** It should be built like John's other plugins (qs-bitwarden-cli, qs-gcal-clock) and target Omarchy 4.5/4.6+.

## Constraints

- **Mail access:** IMAP at `imap.ionos.co.uk:993` over SSL/TLS. The login is the full email address plus the mailbox password; IONOS has no app passwords and no OAuth.
- **Secrets:** the password lives in the system keyring via libsecret (`secret-tool`), under service `qs-amazon-deliveries` and account `customer@example.com`. It is not kept in Bitwarden, because a locked vault would stop updates.
- **Dependencies:** Python 3 standard library only (`imaplib`, `email`) plus `secret-tool`. Nothing to pip-install.

## Approaches considered

1. **The plugin reads IMAP directly (chosen).** A small Python fetcher, run by the Quickshell widget on a timer, prints JSON. Self-contained, no background services, and it matches John's other plugins.
2. Sync mail locally (mbsync/notmuch) and parse it. Rejected: an extra service to install and keep running, for no benefit.
3. Forward Amazon mail to Gmail and read it via the Gmail API. Rejected: Gmail read access is a restricted scope that needs a paid security assessment to publish, and forwarding adds another thing that can break.

## What the emails look like (from John's real samples, Dec 2026)

| Stage | Sender | Subject | Body cues |
|---|---|---|---|
| Ordered | `auto-confirm@amazon.co.uk` | `Ordered: ‘<title>...’` | "Arriving tomorrow", `Order # 202-1111111-1111111` |
| Dispatched | `shipment-tracking@amazon.co.uk` | `Dispatched: ‘<title>...’` | "Arriving tomorrow", order #, "Track package" link |
| Delivered | `order-update@amazon.co.uk` | `Delivered: ‘<title>...’` | "Delivered today", order #, "Track package" link, full item line in the plain-text part |
| Out for delivery | `shipment-tracking@amazon.co.uk` | `Out for delivery: ‘<title>...’` | "Arriving today 1:15 pm - 4:15 pm" (a delivery time window), order #, "Track package" link, item title in body |

Notes:
- The subject title is truncated by Amazon (`...`) and uses curly quotes (‘ ’). Show it as given.
- "Arriving tomorrow" and "Delivered today" are **relative to the email's Date header**, not to now. Resolve them to a real date at parse time. Expect other forms too: a weekday ("Arriving Friday"), a date ("Arriving 12 December") or a range ("Arriving 12 Dec – 15 Dec").

## How it works

**Fetcher (`fetch.py`)**
1. Reads the password from the keyring. If it's missing, outputs `{"error": "no-password"}`.
2. Connects with SSL, logs in and opens INBOX with `EXAMINE` (read-only).
3. Searches for messages from the last 30 days `FROM "amazon.co.uk"`, then keeps only subjects starting with `Ordered:`, `Dispatched:`, `Out for delivery:` or `Delivered:`.
4. For each message, fetches the headers and text/HTML body with `BODY.PEEK[]`, then extracts the stage, title, order number (`\d{3}-\d{7}-\d{7}`), arrival or delivered date and tracking URL.
5. Merges messages into parcels keyed by **order number + shipmentId** (taken from the Track package link). An Ordered email stands in for its order until the first shipment email arrives. The latest stage wins, and the newest email's date breaks ties.
6. Drops Delivered parcels more than 24 hours old, and any parcel whose last email is more than 30 days old.
7. Prints JSON: `{updated, parcels:[{stage, title, order, date, dateLabel, url}]}`, and writes the same to `~/.cache/qs-amazon-deliveries/last.json`.

**Widget (QML)**
- At start-up, shows the cached JSON, then runs the fetcher immediately and every 15 minutes after that.
- Bar: a parcel icon plus the count of non-delivered parcels. Hidden or dimmed when the count is 0. A warning badge appears if the last fetch errored; its tooltip gives the reason (no password, login failed, offline).
- Dropdown: grouped list as in the sketch below. Clicking a row opens `url` with `xdg-open`, falling back to the order-details page built from the order number. A "Last checked HH:MM" footer offers a manual refresh.

```
📦 3
┌──────────────────────────────────────┐
│ Out for delivery                     │
│  • Status 6-Inch White…   13:15–16:15│
│ Dispatched                           │
│  • Zayejod Silicone Sh…   Thu 10 Dec │
│ Ordered                              │
│  • Dryzone Silicone Se…   Thu 10 Dec │
│ Delivered                            │
│  • Status 6-Inch White…   Today 14:31│
│ ──────────────────────────────────── │
│ Last checked 21:05            ⟳      │
└──────────────────────────────────────┘
```

**Setup**
- A one-line setup command stores the password: `secret-tool store --label="qs-amazon-deliveries" service qs-amazon-deliveries account customer@example.com`. The README documents it. The email address, IMAP host and poll interval are plugin settings, with the defaults above.

## Decisions

- John: the dropdown shows a running list; the plugin reads IONOS via IMAP (option 1).
- Claude's calls (correctable): grouped by stage; Delivered items kept for 24 hours; 15-minute polling; strictly read-only; password in the system keyring; 30-day look-back; **Ordered items shown as their own group**, since Amazon sends an email for that stage too; repo name `jaylward/qs-amazon-deliveries`.

## Left to the builder

- Exact Omarchy plugin manifest and layout: copy from qs-gcal-clock and qs-bitwarden-cli.
- Icon choice and styling: follow the active Omarchy theme.
- Parsing robustness: prefer the HTML body, fall back to plain text, and use regexes tested against the three sample emails. Unknown formats are skipped quietly, not crashed on.
- Orders split into several parcels: the order + title key handles the common case. Perfect handling isn't required.

## Addendum, 10 Dec 2026: notifications (v1.1.0)

- John: a desktop notification for every stage change except Ordered (so Dispatched, Out for delivery, Delivered).
- Claude's calls (correctable):
  - The helper compares each real mailbox check with the previous cached list, inside the existing lock, so several monitors still send one notification.
  - Nothing is sent on the first check, after an email change, or when the answer comes from the cache.
  - More than 3 changes at once are combined into one notification.
  - Clicking a notification opens the tracking page (`notify-send -A`, run detached).
  - A "Notify on updates" setting, on by default.
