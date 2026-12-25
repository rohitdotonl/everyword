import QtQuick
import QtQuick.Shapes
import qs.Commons
import qs.Ui

BarWidget {
  id: root
  moduleName: "everyword.panel"
  implicitWidth: icon.implicitWidth
  implicitHeight: icon.implicitHeight

  readonly property bool opened: panelLoader.item ? panelLoader.item.opened : false
  property bool popoutSwitchClosing: false

  function open(fromIcon) { if (panelLoader.item) panelLoader.item.openDictionary(fromIcon === true) }
  function close() { if (panelLoader.item) panelLoader.item.dismiss() }
  function closeForPopoutSwitch() {
    popoutSwitchClosing = true
    close()
    popoutSwitchClosing = false
  }
  function toggle(fromIcon) { if (opened) close(); else open(fromIcon) }

  Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  Loader {
    id: panelLoader
    active: root.bar !== null && root.bar !== undefined
    sourceComponent: DictionaryPanel { bar: root.bar; anchorItem: icon; owner: root }
  }

  ShellIpc {
    target: root.moduleName
    function open(): void { root.open() }
    function toggle(): void { root.toggle(true) }
    function lookup(word: string): void { if (panelLoader.item) panelLoader.item.lookup(word, true) }
    function lookupContext(word: string, sentence: string): void {
      if (panelLoader.item) panelLoader.item.lookup(word, true, sentence)
    }
    function suggest(prefix: string): void {
      if (!panelLoader.item) return
      root.open()
      panelLoader.item.suggest(prefix.slice(0, 80))
    }
    function toggleDetails(): void {
      const panel = panelLoader.item
      if (panel && panel.opened && !panel.libraryOpen && panel.hasDetails)
        panel.detailsOpen = !panel.detailsOpen
    }
    function selection(): void { if (panelLoader.item) panelLoader.item.lookupSelection() }
  }

  WidgetButton {
    id: icon
    anchors.fill: parent
    bar: root.bar
    foreground: root.bar ? root.bar.barForeground : (Color.popups ? Color.popups.text : "#d7daea")
    hasVisualContent: true
    fixedWidth: vertical ? barSize : Style.bar.iconSlot
    fixedHeight: vertical ? Style.bar.iconSlot : barSize
    // The letter from the phone's icon, cut out of a tile.
    Shape {
      anchors.centerIn: parent
      width: 24
      height: 24
      scale: Style.spaceReal(16) / 24 * icon.pressScale
      preferredRendererType: Shape.CurveRenderer
      ShapePath {
        strokeWidth: -1
        fillColor: icon.foreground
        fillRule: ShapePath.OddEvenFill
        PathSvg { path: "M6 1.5H18Q22.5 1.5 22.5 6V18Q22.5 22.5 18 22.5H6Q1.5 22.5 1.5 18V6Q1.5 1.5 6 1.5ZM7.5 5.6H16.9V8.6H10.9V10.5H15.8V13.5H10.9V15.4H16.9V18.4H7.5Z" }
      }
    }
    tooltipText: strings.t("everyword")
    onPressed: function(button) { if (button === Qt.LeftButton) root.toggle(true) }
  }
}
