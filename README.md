# qs-amazon-deliveries

An Omarchy bar widget for your **Amazon UK** parcels. It reads the order
emails Amazon sends you and shows what's on its way.

```
📦 3
┌──────────────────────────────────────┐
│ OUT FOR DELIVERY                     │
│  Status 6-Inch White…   13:15–16:15  │
│ DISPATCHED                           │
│  Zayejod Silicone Sh…   Tomorrow     │
│ ORDERED                              │
│  Dryzone Silicone Se…   Tomorrow     │
│ DELIVERED                            │
│  Desk lamp...           Today 14:31  │
│ Last checked 21:05               ⟳   │
└──────────────────────────────────────┘
```

- The bar shows a parcel icon and the number of parcels on the way. When
  nothing is coming, the icon dims.
- Click it to see the list, grouped by stage: out for delivery, dispatched,
  ordered, and anything delivered in the last 24 hours.
- Each row shows when the parcel is due. Out-for-delivery parcels show
  Amazon's delivery window.
- Hover a row to see the full item name and order number. Click it to open
  Amazon's tracking page.
- **Read-only.** The mailbox is opened read-only and messages are read
  without being marked as read. Nothing is moved, flagged or deleted.
- A desktop notification when a parcel is dispatched, out for delivery or
  delivered. Click it to open the tracking page. If several parcels change at
  once you get one combined notification, and nothing is sent for new orders.
- Works offline: it keeps showing what it last found, dimmed, with a note.

Keys while the list is open: `r` checks now, `Esc` closes. Right-clicking
the icon also checks now.

---

## Install

```bash
omarchy plugin add https://github.com/jaylward/qs-amazon-deliveries --enable
```

When it asks for a section, choose **right**.

Requirements: `python3`, `secret-tool`, `xdg-open`, `wl-copy` and
`notify-send`. A stock Omarchy install already has all five.

---

## Connect your mailbox

1. Open the widget's settings and set **Email address** to the mailbox
   your Amazon emails go to.
2. Store that mailbox's password in the desktop keyring:

   ```bash
   secret-tool store --label="qs-amazon-deliveries" service qs-amazon-deliveries account you@example.com
   ```

   Type the password when asked. The plugin reads it from the keyring each
   time it checks, and never writes it to a file or log. The popup shows
   this command with your address filled in, and you can click it to copy.
3. Press `r` in the popup, or wait for the next check.

**IONOS** mailboxes work as they are (`imap.ionos.co.uk`, port 993, SSL).
For any other mail provider that offers IMAP over SSL, change
**IMAP server**. Some providers, such as Gmail, need an app password
instead of your normal one.

To change the password, run the same `secret-tool store` line again. To
remove it:

```bash
secret-tool clear service qs-amazon-deliveries account you@example.com
```

---

## Settings

| Setting | Default | |
|---|---|---|
| Email address | (empty) | The mailbox to read |
| IMAP server | `imap.ionos.co.uk` | Port 993, SSL |
| Check every (minutes) | 15 | Opening the list also checks |
| Look back (days) | 30 | How far back to read Amazon emails |
| Notify on updates | on | Dispatched, out for delivery and delivered |

Turn notifications off from a terminal with
`omarchy bar set io.github.jaylward.qs-amazon-deliveries notify false`.

---

## How it works

`bin/amazon-helper` is a small Python program that uses only the standard
library. Every time it checks, it:

1. Reads the password from the keyring and logs in to the mailbox over SSL.
2. Opens `INBOX` with `EXAMINE` (read-only) and searches for mail from
   `amazon.co.uk` from the last 30 days.
3. Reads just the subject lines first, then downloads only the emails whose
   subject starts with `Ordered:`, `Dispatched:`, `Out for delivery:` or
   `Delivered:`. Marketing mail is never downloaded. Everything is read with
   `BODY.PEEK`, which doesn't mark messages as read.
4. Reads the plain-text part of each email for the order number, the
   tracking link, the item name and the "Arriving …" line. "Arriving
   tomorrow" is worked out from when the email was sent, in UK time.
5. Merges the emails into one entry per parcel, keyed by order number and
   Amazon's shipment ID, and keeps the furthest stage each parcel has
   reached. Delivered parcels drop off after 24 hours. A parcel more than
   3 days past its expected date with no newer email (usually one that was
   cancelled or refunded) is dropped too.
6. Prints the result as JSON, and keeps a copy in
   `~/.cache/qs-amazon-deliveries/last.json` (readable only by you). That
   copy is what the bar shows the moment it starts. With several monitors,
   only one bar asks the mail server, and the others read that copy.
7. Compares the new list with that copy. Any parcel that has moved on to
   Dispatched, Out for delivery or Delivered gets a notification. Nothing is
   sent on the very first check, or after you change the email address.

This only works with Amazon **UK** emails in English (`@amazon.co.uk`).

---

## Tests

```bash
python3 tests/test_helper.py               # parsing, dates, merging, mailbox (faked)
TZ=Europe/London node tests/model.test.js  # list grouping and labels
```

The fixtures in `tests/fixtures/` are real Amazon UK emails, cut down to
their plain-text part, with the personal details replaced by made-up ones.

## License

MIT
