import QtQuick
import Quickshell
import qs.Commons
import qs.Commons as Commons
import qs.Ui
import "DeliveriesModel.js" as Model

// The deliveries popup: Amazon parcels grouped by stage (out for delivery,
// dispatched, ordered, delivered in the last day). Clicking a parcel opens
// its Amazon tracking page. Read-only.
//
// BarWidget.qml owns the data and hands this panel the button to anchor
// against.
Panel {
  id: root
  moduleName: "io.github.jaylward.qs-amazon-deliveries"
  ipcTarget: "io.github.jaylward.qs-amazon-deliveries"
  manageIpc: false

  property var anchorItem: null
  property var hostWidget: null
  readonly property var barIdentity: hostWidget || root

  // Injected by BarWidget.qml.
  property var deliveries: null

  property double nowMs: Date.now()
  readonly property string status: deliveries ? deliveries.status : "loading"
  readonly property var groups: Model.groups(deliveries ? deliveries.parcels : [])
  readonly property string account: deliveries ? deliveries.email : ""
  readonly property string setupCommand: "secret-tool store --label=\"qs-amazon-deliveries\" service qs-amazon-deliveries account "
    + (account !== "" ? account : "you@example.com")
  readonly property string checkedText: {
    if (!deliveries || deliveries.updated === "") return ""
    var t = new Date(deliveries.updated)
    if (isNaN(t.getTime())) return ""
    return "Last checked " + (t.getHours() < 10 ? "0" : "") + t.getHours() + ":" + (t.getMinutes() < 10 ? "0" : "") + t.getMinutes()
  }

  readonly property color contentForeground: bar ? bar.foreground : Commons.Color.foreground
  readonly property color dimForeground: Qt.darker(contentForeground, 1.5)
  readonly property string contentFontFamily: bar ? bar.fontFamily : Style.font.family

  function open() {
    root.nowMs = Date.now()
    if (deliveries) deliveries.refresh(60)
    root.controller.show()
  }

  function close() {
    root.controller.hide()
  }

  function toggle() {
    if (root.opened) root.close()
    else root.open()
  }

  function switchPanel(direction) {
    if (root.bar && typeof root.bar.switchPanelFrom === "function")
      return root.bar.switchPanelFrom(root.barIdentity, direction)
    return false
  }

  // Only Amazon's own pages are opened, through xdg-open so the person's
  // browser is used.
  function openLink(url) {
    var text = String(url || "")
    if (!/^https:\/\/www\.amazon\.co\.uk\//.test(text)) return
    Quickshell.execDetached(["xdg-open", text])
    root.close()
  }

  Timer {
    interval: 60000
    repeat: true
    running: root.opened
    onTriggered: root.nowMs = Date.now()
  }

  KeyboardPanel {
    id: panel
    anchorItem: root.anchorItem
    owner: root.barIdentity
    bar: root.bar
    open: root.opened
    centerOnBar: false
    focusTarget: panel.loadedContent
    contentWidth: panel.fittedContentWidth(Style.space(420))
    contentHeight: panel.fittedContentHeight(panel.loadedContentHeight)

    content: PanelKeyCatcher {
      id: keyCatcher
      implicitHeight: listColumn.implicitHeight
      anchors.fill: parent
      onCloseRequested: root.close()
      onTabRequested: function(direction) { root.switchPanel(direction) }
      onTextKey: function(t) {
        if ((t === "r" || t === "R") && root.deliveries) root.deliveries.refresh(0)
      }

      Flickable {
        id: scroll
        anchors.fill: parent
        contentWidth: width
        contentHeight: listColumn.implicitHeight
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        interactive: contentHeight > height

        Column {
          id: listColumn
          width: scroll.width
          spacing: Style.space(10)
          padding: Style.space(4)

          // ---- Setup states.
          Text {
            width: parent.width - parent.padding * 2
            visible: root.status === "no_email"
            wrapMode: Text.WordWrap
            textFormat: Text.PlainText
            text: "Set your email address in this widget's settings to start tracking Amazon deliveries."
            color: root.contentForeground
            font.family: root.contentFontFamily
            font.pixelSize: Style.font.body
          }

          Column {
            width: parent.width - parent.padding * 2
            visible: root.status === "no_password"
            spacing: Style.space(8)

            Text {
              width: parent.width
              wrapMode: Text.WordWrap
              textFormat: Text.PlainText
              text: "Store your mailbox password in the keyring by running this in a terminal:"
              color: root.contentForeground
              font.family: root.contentFontFamily
              font.pixelSize: Style.font.body
            }

            Rectangle {
              width: parent.width
              height: commandText.implicitHeight + Style.space(16)
              radius: Style.cornerRadius
              color: commandMouse.containsMouse
                ? Style.hoverFillFor(root.contentForeground, Commons.Color.accent)
                : Qt.rgba(root.contentForeground.r, root.contentForeground.g, root.contentForeground.b, 0.08)

              Text {
                id: commandText
                anchors.fill: parent
                anchors.margins: Style.space(8)
                wrapMode: Text.WrapAnywhere
                textFormat: Text.PlainText
                text: root.setupCommand
                color: root.contentForeground
                font.family: "monospace"
                font.pixelSize: Style.font.caption
              }

              MouseArea {
                id: commandMouse
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: {
                  Quickshell.execDetached(["wl-copy", root.setupCommand])
                  copiedHint.visible = true
                }
              }
            }

            Text {
              id: copiedHint
              visible: false
              textFormat: Text.PlainText
              text: "Copied. Paste it into a terminal, enter the password, then press R here."
              color: root.dimForeground
              font.family: root.contentFontFamily
              font.pixelSize: Style.font.caption
            }
          }

          // ---- Something went wrong.
          Text {
            width: parent.width - parent.padding * 2
            visible: root.deliveries !== null && root.deliveries.errorCode !== ""
            wrapMode: Text.WordWrap
            textFormat: Text.PlainText
            text: root.deliveries
              ? (root.deliveries.errorCode === "offline"
                  ? "Offline · showing what was checked earlier"
                  : root.deliveries.errorMessage)
              : ""
            color: Commons.Color.urgent
            font.family: root.contentFontFamily
            font.pixelSize: Style.font.caption
          }

          Text {
            width: parent.width - parent.padding * 2
            visible: root.status === "ready" && root.groups.length === 0
            textFormat: Text.PlainText
            text: "Nothing on the way."
            color: root.dimForeground
            font.family: root.contentFontFamily
            font.pixelSize: Style.font.body
          }

          Text {
            visible: root.status === "loading"
            textFormat: Text.PlainText
            text: "Checking your mailbox…"
            color: root.dimForeground
            font.family: root.contentFontFamily
            font.pixelSize: Style.font.body
          }

          // ---- The list.
          Repeater {
            model: root.groups

            Column {
              id: group
              required property var modelData
              width: listColumn.width - listColumn.padding * 2
              spacing: Style.space(2)
              opacity: root.deliveries && root.deliveries.stale && root.deliveries.errorCode !== "" ? 0.6 : 1

              Text {
                textFormat: Text.PlainText
                text: String(group.modelData.label).toUpperCase()
                color: root.dimForeground
                font.family: root.contentFontFamily
                font.pixelSize: Style.font.caption
                font.letterSpacing: 1
                font.bold: true
                bottomPadding: Style.space(2)
              }

              Repeater {
                model: group.modelData.items

                Rectangle {
                  id: row
                  required property var modelData
                  width: group.width
                  height: Math.max(titleText.implicitHeight, whenText.implicitHeight) + Style.space(10)
                  radius: Style.cornerRadius
                  color: rowMouse.containsMouse
                    ? Style.hoverFillFor(root.contentForeground, Commons.Color.accent)
                    : "transparent"

                  Text {
                    id: titleText
                    anchors.left: parent.left
                    anchors.leftMargin: Style.space(6)
                    anchors.right: whenText.left
                    anchors.rightMargin: Style.space(12)
                    anchors.verticalCenter: parent.verticalCenter
                    elide: Text.ElideRight
                    textFormat: Text.PlainText
                    text: row.modelData.title
                    color: root.contentForeground
                    font.family: root.contentFontFamily
                    font.pixelSize: Style.font.body
                  }

                  Text {
                    id: whenText
                    anchors.right: parent.right
                    anchors.rightMargin: Style.space(6)
                    anchors.verticalCenter: parent.verticalCenter
                    textFormat: Text.PlainText
                    text: Model.rowLabel(row.modelData, root.nowMs)
                    color: row.modelData.stage === "out_for_delivery"
                      ? Style.selectedStateColor(root.contentForeground, Commons.Color.accent)
                      : root.dimForeground
                    font.family: root.contentFontFamily
                    font.pixelSize: Style.font.bodySmall
                  }

                  MouseArea {
                    id: rowMouse
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: root.openLink(row.modelData.url)
                  }

                  PanelToolTip {
                    visible: rowMouse.containsMouse && String(row.modelData.fullTitle || "") !== ""
                    text: String(row.modelData.fullTitle || "") + "\nOrder " + row.modelData.order
                    fontFamily: root.contentFontFamily
                  }
                }
              }
            }
          }

          // ---- Footer.
          Item {
            width: parent.width - parent.padding * 2
            height: Math.max(checkedLabel.implicitHeight, refreshButton.implicitHeight)
            visible: root.status === "ready" || root.status === "error"

            Text {
              id: checkedLabel
              anchors.left: parent.left
              anchors.verticalCenter: parent.verticalCenter
              textFormat: Text.PlainText
              text: root.deliveries && root.deliveries.busy ? "Checking…" : root.checkedText
              color: Qt.darker(root.contentForeground, 2.1)
              font.family: root.contentFontFamily
              font.pixelSize: Style.font.caption
            }

            PanelActionButton {
              id: refreshButton
              anchors.right: parent.right
              anchors.rightMargin: -Style.space(8)
              anchors.verticalCenter: parent.verticalCenter
              iconText: "󰑓"
              tooltipText: "Check now (R)"
              foreground: root.contentForeground
              fontFamily: root.contentFontFamily
              opacity: root.deliveries && root.deliveries.busy ? 0.4 : 1
              onClicked: if (root.deliveries) root.deliveries.refresh(0)
            }
          }
        }
      }
    }
  }
}
