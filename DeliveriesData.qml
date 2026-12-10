import QtQuick
import Quickshell
import Quickshell.Io

// Amazon parcels for the bar and panel, read-only, through bin/amazon-helper.
// Shows the last cached list straight away, then refreshes from the mailbox
// on a timer.
Item {
  id: root

  // Settings, bound by the widget.
  property string email: ""
  property string imapHost: "imap.ionos.co.uk"
  property int refreshMinutes: 15
  property int lookbackDays: 30
  property bool notify: true

  // "loading" | "no_email" | "no_password" | "ready" | "error"
  property string status: "loading"
  property string errorCode: ""
  property string errorMessage: ""
  property bool stale: false
  property var parcels: []
  property string updated: ""
  readonly property bool busy: fetchProc.running

  readonly property string helperPath: decodeURIComponent(String(Qt.resolvedUrl("bin/amazon-helper")).replace(/^file:\/\//, ""))

  function helper(args) {
    return ["python3", root.helperPath].concat(args)
  }

  function parse(text) {
    try {
      var lines = String(text || "").trim().split("\n")
      return JSON.parse(lines[lines.length - 1])
    } catch (e) {
      return { ok: false, error: "internal", message: "The helper gave an unreadable answer." }
    }
  }

  function applyAnswer(answer, fromCache) {
    if (answer.ok) {
      root.parcels = answer.parcels || []
      root.updated = String(answer.updated || "")
      root.stale = fromCache === true
      if (!fromCache) { root.errorCode = ""; root.errorMessage = "" }
      root.status = "ready"
      return
    }
    var code = String(answer.error || "internal")
    if (code === "no_cache") return
    if (code === "no_password" || code === "no_email") {
      root.status = code
      root.errorCode = ""
      root.errorMessage = ""
      return
    }
    root.errorCode = code
    root.errorMessage = String(answer.message || "")
    // With a list already on screen, a failed refresh only dims it.
    root.stale = root.parcels.length > 0 || root.updated !== ""
    root.status = root.stale ? "ready" : "error"
  }

  // `maxAgeSec` 0 always asks the mail server; otherwise a cached check
  // younger than that is answer enough (and other monitors' bars share it).
  function refresh(maxAgeSec) {
    if (fetchProc.running) return
    if (root.email === "") { root.status = "no_email"; return }
    fetchProc.command = root.helper(["fetch", "--email", root.email, "--host", root.imapHost,
      "--days", String(root.lookbackDays), "--max-age", String(maxAgeSec === undefined ? 0 : maxAgeSec)]
      .concat(root.notify ? ["--notify"] : []))
    fetchProc.running = true
  }

  function start() {
    cachedProc.running = true
  }

  onEmailChanged: if (root.status !== "loading") root.refresh(0)

  Component.onCompleted: start()

  Timer {
    interval: Math.max(1, root.refreshMinutes) * 60000
    repeat: true
    // Keeps trying while setup is pending too, so a keyring unlocked late or
    // a password stored from a terminal is picked up on its own.
    running: root.status !== "loading" && root.status !== "no_email"
    onTriggered: root.refresh(Math.max(30, root.refreshMinutes * 60 - 30))
  }

  // Shown first, before any network: whatever the last fetch left.
  Process {
    id: cachedProc
    command: root.helper(["cached"])
    stdout: StdioCollector {
      waitForEnd: true
      onStreamFinished: {
        root.applyAnswer(root.parse(text), true)
        root.refresh(60)
      }
    }
  }

  Process {
    id: fetchProc
    stdout: StdioCollector {
      waitForEnd: true
      onStreamFinished: root.applyAnswer(root.parse(text), false)
    }
  }
}
