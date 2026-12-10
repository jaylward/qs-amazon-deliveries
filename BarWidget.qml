import QtQuick
import qs.Commons
import qs.Ui
import "DeliveriesModel.js" as Model

// A parcel icon and the number of Amazon parcels on their way. Click for the
// list. Read-only: the mailbox is never changed.
BarWidget {
  id: root
  moduleName: "io.github.jaylward.qs-amazon-deliveries"

  readonly property alias deliveries: deliveriesData
  readonly property int count: Model.countOnTheWay(deliveriesData.parcels)
  readonly property bool warning: deliveriesData.errorCode !== ""
    || deliveriesData.status === "no_password" || deliveriesData.status === "no_email"

  DeliveriesData {
    id: deliveriesData
    email: String(root.setting("email", ""))
    imapHost: String(root.setting("imapHost", "imap.ionos.co.uk"))
    refreshMinutes: Number(root.setting("refreshMinutes", 15))
    lookbackDays: Number(root.setting("lookbackDays", 30))
    notify: root.setting("notify", true) !== false && String(root.setting("notify", true)) !== "false"
  }

  readonly property string tooltip: {
    if (deliveriesData.status === "no_email") return "Amazon deliveries · set your email in the widget settings"
    if (deliveriesData.status === "no_password") return "Amazon deliveries · mailbox password not stored yet"
    if (deliveriesData.errorCode !== "") return "Amazon deliveries · " + deliveriesData.errorMessage
    if (root.count === 0) return "No Amazon parcels on the way"
    return root.count === 1 ? "1 Amazon parcel on the way" : root.count + " Amazon parcels on the way"
  }

  // ---- Popup shape contract (Bar.findPanelWidget needs open/close/opened
  //      on the bar-widget root).
  readonly property bool opened: panelLoader.item ? panelLoader.item.opened === true : false

  function open() { if (panelLoader.item) panelLoader.item.open() }
  function close() { if (panelLoader.item) panelLoader.item.close() }
  function togglePanel() { if (panelLoader.item) panelLoader.item.toggle() }

  readonly property real openPanelIndicatorWidth: button.labelWidth
  readonly property real openPanelIndicatorHeight: Math.max(Style.space(10), Math.round(Style.bar.iconSlot * 0.55))

  readonly property bool popoutSwitchClosing: panelLoader.item ? panelLoader.item.popoutSwitchClosing === true : false

  function closeForPopoutSwitch() {
    if (panelLoader.item) panelLoader.item.closeForPopoutSwitch()
  }

  // After suspend the list is behind: fetch again.
  function resync() { deliveriesData.refresh(60) }
  function refresh() { deliveriesData.refresh(0) }

  function injectPanel() {
    var target = panelLoader.item
    if (!target) return
    if ("bar" in target) target.bar = root.bar
    if ("settings" in target) target.settings = root.settings
    if ("anchorItem" in target) target.anchorItem = button
    if ("hostWidget" in target) target.hostWidget = root
    if ("deliveries" in target) target.deliveries = deliveriesData
  }

  implicitWidth: button.implicitWidth
  implicitHeight: button.implicitHeight

  onBarChanged: injectPanel()
  onSettingsChanged: injectPanel()

  Loader {
    id: panelLoader
    active: true
    source: Qt.resolvedUrl("Panel.qml")
    visible: false
    onLoaded: {
      root.injectPanel()
      Qt.callLater(root.injectPanel)
    }
  }

  ShellIpc {
    target: "io.github.jaylward.qs-amazon-deliveries"

    function refresh(): void { root.refresh() }
    function resync(): void { root.resync() }
    function open(): void { root.open() }
    function close(): void { root.close() }
    function show(): void { root.open() }
    function hide(): void { root.close() }
    function toggle(): void { root.togglePanel() }
  }

  WidgetButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    // nf-md-package_variant_closed; the count only when something is coming.
    text: root.vertical ? "󰏗" : (root.count > 0 ? "󰏗 " + root.count : "󰏗")
    labelVisible: true
    hasVisualContent: true
    horizontalMargin: 8.75
    verticalPadding: 8.75
    tooltipText: root.tooltip
    opacity: root.count > 0 || root.warning ? 1 : 0.45
    pressFeedbackButtons: Qt.NoButton

    onPressed: function(b) {
      if (b === Qt.RightButton) root.refresh()
      else root.togglePanel()
    }

    // Warning dot: setup needed or the last check failed.
    Rectangle {
      visible: root.warning
      width: Style.space(6)
      height: width
      radius: width / 2
      color: Color.urgent
      anchors.top: parent.top
      anchors.right: parent.right
      anchors.topMargin: Style.space(5)
      anchors.rightMargin: Style.space(4)
    }
  }
}
