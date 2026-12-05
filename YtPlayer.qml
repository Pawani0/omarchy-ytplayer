import QtQuick
import QtQuick.Effects
import qs.Commons
import qs.Commons as Commons
import qs.Ui

// YouTube music player for the bar. mpv + yt-dlp do the playing in a small background
// process (backend/player.py, started on first use); this file is only the UI.
BarWidget {
  id: root
  moduleName: "rishabhpawani.ytplayer"

  readonly property string backendPath: Qt.resolvedUrl("backend/player.py").toString().replace("file://", "")
  readonly property string apiBase: "http://127.0.0.1:8766"
  readonly property var skins: ["vinyl", "pill", "cassette", "island", "terminal", "glass", "orbit", "edge"]

  // Guarded: the shell instantiates a widget bare before it hands over the bar.
  readonly property color fg: bar ? bar.foreground : Commons.Color.foreground
  readonly property string fontFam: bar ? bar.fontFamily : Style.font.family

  property bool up: false
  property bool starting: false
  property string title: ""
  property string artist: ""
  property string vid: ""
  property real pos: 0
  property real dur: 0
  property bool paused: true
  property string skin: "vinyl"
  property bool popupOpen: false
  readonly property int termCells: 22  // terminal style: width of its text progress bar
  readonly property int termFilled: dur > 0 ? Math.round(pos / dur * termCells) : 0

  readonly property bool playing: up && !paused && dur > 0
  readonly property bool animating: playing && popupOpen && !Style.reduceMotion
  // Thumbnail from a fixed host; the id is validated by the backend as 11 URL-safe characters.
  readonly property string artUrl: vid !== "" && popup.visible ? "https://i.ytimg.com/vi/" + vid + "/mqdefault.jpg" : ""

  // Shape contract for bar routing (summon/hide/toggle) and keybindings.
  readonly property bool opened: popupOpen
  function open() { if (!up) startBackend(); popupOpen = true }
  function close() { popupOpen = false }
  function toggle() { popupOpen ? close() : open() }
  function openSearch() { open(); search.text = ""; search.forceActiveFocus() }

  implicitWidth: button.implicitWidth
  implicitHeight: button.implicitHeight

  Commons.Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  // ---- backend ------------------------------------------------------------
  function api(path, post, done) {
    var x = new XMLHttpRequest()
    x.onreadystatechange = function() {
      if (x.readyState !== 4) return
      var data = null
      if (x.status === 200) { try { data = JSON.parse(x.responseText) } catch (e) { data = null } }
      if (done) done(data)
    }
    x.open(post ? "POST" : "GET", apiBase + path)
    x.send()
  }

  function startBackend() {
    if (starting || !bar) return
    starting = true
    bar.run("setsid python3 '" + backendPath + "' >/dev/null 2>&1 &")
    startGuard.restart()
  }

  function poll() {
    api("/api/state", false, function(s) {
      if (!s) { root.up = false; return }
      root.up = true; root.starting = false
      root.title = String(s.title); root.artist = String(s.artist); root.vid = String(s.id)
      root.pos = Number(s.pos); root.dur = Number(s.dur); root.paused = !!s.pause
      root.skin = String(s.skin)
    })
  }

  function cmd(c) { api("/api/cmd?c=" + c, true, function() { root.poll() }) }
  function seekPercent(p) { api("/api/cmd?c=seek&v=" + Math.max(0, Math.min(100, p)), true, function() { root.poll() }) }
  function load(text) { var t = String(text).trim(); if (t !== "") api("/api/load?q=" + encodeURIComponent(t), true, null) }
  function nextSkin() {
    var s = skins[(skins.indexOf(skin) + 1) % skins.length]
    skin = s
    api("/api/skin?name=" + s, true, null)
  }
  function quitPlayer() { api("/api/quit", true, null); up = false; close() }

  function skinComponent(n) {
    switch (n) {
    case "pill": return pillSkin
    case "cassette": return cassetteSkin
    case "island": return islandSkin
    case "terminal": return terminalSkin
    case "glass": return glassSkin
    case "orbit": return orbitSkin
    case "edge": return edgeSkin
    default: return vinylSkin
    }
  }

  function fmt(s) {
    s = Math.max(0, Math.floor(s))
    return Math.floor(s / 60) + ":" + (s % 60 < 10 ? "0" : "") + (s % 60)
  }

  // The floating widget's app-menu entry ships with this plugin: write it (idempotent) once the shell hands over the bar.
  property bool launcherChecked: false
  onBarChanged: if (bar && !launcherChecked) { launcherChecked = true; bar.run("python3 '" + backendPath + "' --install >/dev/null 2>&1") }

  Component.onCompleted: poll()  // one look at startup, so the icon knows if music is already playing

  Timer {
    interval: root.popupOpen ? 500 : 3000
    running: root.up || root.popupOpen
    repeat: true
    onTriggered: root.poll()
  }
  Timer { id: startGuard; interval: 10000; onTriggered: root.starting = false }

  ShellIpc {
    target: "rishabhpawani.ytplayer"
    function toggle(): void { root.toggle() }
    function open(): void { root.open() }
    function close(): void { root.close() }
    function search(): void { root.openSearch() }
    function playPause(): void { root.cmd("toggle") }
    function next(): void { root.cmd("next") }
    function previous(): void { root.cmd("prev") }
  }

  // ---- bar button ---------------------------------------------------------
  BarIconButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    text: "\u{F075A}"
    active: root.playing
    tooltipText: root.title !== "" && root.up ? root.title : strings.t("tooltip.hint")
    onPressed: function(b) {
      if (b === Qt.MiddleButton) root.cmd("toggle")
      else if (b === Qt.RightButton) root.cmd("next")
      else root.toggle()
    }
  }

  // ---- the card -----------------------------------------------------------
  component Art: Rectangle {
    radius: Style.spacing.labelGap
    color: Style.normalFillFor(root.fg, Commons.Color.accent)
    SizedImage { id: artPic; anchors.fill: parent; crop: true; cache: false; url: root.artUrl; visible: false; layer.enabled: true }
    // clip:true ignores rounded corners, so mask the picture to the radius instead
    Item {
      id: artMask; anchors.fill: parent; visible: false; layer.enabled: true
      Rectangle { anchors.fill: parent; radius: parent.parent.radius; color: "black" }
    }
    MultiEffect {
      anchors.fill: parent; source: artPic; visible: String(root.artUrl) !== ""
      maskEnabled: true; maskSource: artMask; maskThresholdMin: 0.5; maskSpreadAtMin: 1.0
    }
  }

  component Titles: Column {
    property int align: Text.AlignHCenter
    spacing: Style.space(2)
    width: parent ? parent.width : 0
    Text {
      width: parent.width
      textFormat: Text.PlainText
      text: root.up ? (root.title || strings.t("nothing")) : strings.t("starting")
      color: root.fg
      font.family: root.fontFam
      font.pixelSize: Style.font.subtitle
      font.bold: true
      elide: Text.ElideRight
      horizontalAlignment: parent.align
    }
    Text {
      width: parent.width
      textFormat: Text.PlainText
      text: root.artist
      visible: text !== ""
      color: Qt.darker(root.fg, 1.3)
      font.family: root.fontFam
      font.pixelSize: Style.font.bodySmall
      elide: Text.ElideRight
      horizontalAlignment: parent.align
    }
  }

  KeyboardPanel {
    id: popup
    anchorItem: root
    bar: root.bar
    owner: root
    open: root.popupOpen
    focusTarget: search
    contentWidth: popup.fittedContentWidth(Style.space(320))
    contentHeight: popup.fittedContentHeight(column.implicitHeight)

    Column {
      id: column
      width: parent.width
      spacing: Style.space(10)

      TextField {
        id: search
        width: parent.width
        placeholderText: strings.t("search.placeholder")
        foreground: root.fg
        font.family: root.fontFam
        onAccepted: { root.load(text); text = "" }
        Keys.onEscapePressed: root.close()
      }

      Loader {
        width: parent.width
        sourceComponent: root.skinComponent(root.skin)
      }

      Column {
        width: parent.width
        spacing: 0
        PanelSlider {
          width: parent.width
          bar: root.bar
          maximum: Math.max(1, root.dur)
          value: root.pos
          enabled: root.dur > 0
          onReleased: function(v) { root.seekPercent(v / Math.max(1, root.dur) * 100) }
        }
        Item {
          width: parent.width
          height: timeLeft.implicitHeight
          Text { id: timeLeft; textFormat: Text.PlainText; text: root.fmt(root.pos); color: Qt.darker(root.fg, 1.4); font.family: root.fontFam; font.pixelSize: Style.font.caption }
          Text { anchors.right: parent.right; textFormat: Text.PlainText; text: root.fmt(root.dur); color: Qt.darker(root.fg, 1.4); font.family: root.fontFam; font.pixelSize: Style.font.caption }
        }
      }

      Row {
        anchors.horizontalCenter: parent.horizontalCenter
        spacing: Style.space(6)
        LayoutMirroring.enabled: false
        LayoutMirroring.childrenInherit: true
        Button {
          iconText: "\u{F04AE}"
          foreground: root.fg
          horizontalPadding: Style.spacing.controlPaddingX
          verticalPadding: Style.spacing.controlPaddingY
          onClicked: root.cmd("prev")
        }
        Button {
          iconText: root.paused ? "\u{F040A}" : "\u{F03E4}"
          foreground: root.fg
          horizontalPadding: Style.spacing.panelGap
          verticalPadding: Style.spacing.controlPaddingY
          iconSize: Style.font.iconLarge
          onClicked: root.cmd("toggle")
        }
        Button {
          iconText: "\u{F04AD}"
          foreground: root.fg
          horizontalPadding: Style.spacing.controlPaddingX
          verticalPadding: Style.spacing.controlPaddingY
          onClicked: root.cmd("next")
        }
      }

      PanelSeparator { foreground: root.fg }

      Row {
        anchors.horizontalCenter: parent.horizontalCenter
        spacing: Style.space(6)
        Button {
          iconText: "\u{F03CC}"
          tooltipText: strings.t("popout")
          foreground: root.fg
          horizontalPadding: Style.spacing.controlPaddingX
          verticalPadding: Style.spacing.controlPaddingY
          onClicked: { api("/api/window?a=show", true, null); root.close() }
        }
        Button {
          iconText: "\u{F043B}"
          tooltipText: strings.t("radio")
          foreground: root.fg
          horizontalPadding: Style.spacing.controlPaddingX
          verticalPadding: Style.spacing.controlPaddingY
          onClicked: api("/api/radio", true, null)
        }
        Button {
          iconText: "\u{F03D8}"
          tooltipText: strings.t("style")
          foreground: root.fg
          horizontalPadding: Style.spacing.controlPaddingX
          verticalPadding: Style.spacing.controlPaddingY
          onClicked: root.nextSkin()
        }
        Button {
          iconText: "\u{F0425}"
          tooltipText: strings.t("quit")
          foreground: root.fg
          horizontalPadding: Style.spacing.controlPaddingX
          verticalPadding: Style.spacing.controlPaddingY
          onClicked: root.quitPlayer()
        }
      }
    }
  }

  // ---- styles ---------------------------------------------------------------
  Component {
    id: vinylSkin
    Column {
      spacing: Style.space(8)
      Item {
        width: parent.width
        height: Style.space(150)
        Item {
          id: disc
          anchors.centerIn: parent
          width: Style.space(140)
          height: width
          Rectangle { anchors.fill: parent; radius: width / 2; color: "#14141a"; border.color: Qt.rgba(1, 1, 1, 0.14); border.width: 1 }
          Repeater {
            model: 4
            Rectangle {
              anchors.centerIn: parent
              width: disc.width * (0.9 - index * 0.14); height: width; radius: width / 2
              color: "transparent"; border.color: Qt.rgba(1, 1, 1, 0.07); border.width: 1
            }
          }
          Rectangle {
            anchors.centerIn: parent
            width: disc.width * 0.34; height: width; radius: width / 2
            color: Commons.Color.accent
            Rectangle { x: parent.width / 2 - width / 2; y: Style.space(4); width: Style.space(5); height: width; radius: width / 2; color: "#14141a" }  // spin marker
            Rectangle { anchors.centerIn: parent; width: Style.space(6); height: width; radius: width / 2; color: "#14141a" }
          }
          RotationAnimator on rotation { from: 0; to: 360; duration: 6000; loops: Animation.Infinite; running: root.animating }
        }
      }
      Titles {}
    }
  }

  Component {
    id: glassSkin
    Column {
      spacing: Style.space(8)
      Item {
        width: parent.width
        height: Math.round(width * 9 / 16)
        Rectangle { anchors.fill: parent; radius: Style.spacing.labelGap; color: Style.normalFillFor(root.fg, Commons.Color.accent) }
        SizedImage {
          anchors.fill: parent
          crop: true
          cache: false
          url: root.artUrl
          visible: String(url) !== ""
        }
      }
      Titles {}
    }
  }

  Component {
    id: terminalSkin
    Rectangle {
      id: term
      width: parent ? parent.width : 0
      height: termColumn.implicitHeight + Style.space(24)
      color: "transparent"
      border.color: Commons.Color.accent
      border.width: 1

      Column {
        id: termColumn
        anchors.left: parent.left; anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
        anchors.margins: Style.space(12)
        spacing: Style.space(4)
        Text {
          width: parent.width; textFormat: Text.PlainText; elide: Text.ElideRight
          text: root.up ? (root.title || strings.t("nothing")) : strings.t("starting")
          color: Commons.Color.accent; font.family: "monospace"; font.pixelSize: Style.font.body; font.bold: true
        }
        Text {
          width: parent.width; textFormat: Text.PlainText; elide: Text.ElideRight; visible: text !== ""
          text: root.artist
          color: Qt.darker(root.fg, 1.3); font.family: "monospace"; font.pixelSize: Style.font.bodySmall
        }
        Text {
          width: parent.width; textFormat: Text.PlainText
          text: "━".repeat(root.termFilled) + "─".repeat(root.termCells - root.termFilled)
          color: Commons.Color.accent; font.family: "monospace"; font.pixelSize: Style.font.body
        }
      }
    }
  }

  Component {
    id: pillSkin
    Row {
      width: parent ? parent.width : 0
      height: Style.space(56)
      spacing: Style.space(10)
      Art { width: parent.height; height: width }
      Titles { width: parent.width - Style.space(66); align: Text.AlignLeft; anchors.verticalCenter: parent.verticalCenter }
    }
  }

  Component {
    id: cassetteSkin
    Rectangle {
      width: parent ? parent.width : 0
      height: Style.space(132)
      radius: Style.space(10)
      color: "#2f7078"
      border.color: "#1d4a50"
      border.width: 2
      Rectangle {
        id: label
        x: Style.space(12); y: Style.space(12)
        width: parent.width - Style.space(24); height: Style.space(40)
        radius: Style.space(5); color: "#f3efe4"
        Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: Style.space(3); color: "#e4572e" }
        Text {
          anchors.fill: parent; anchors.margins: Style.space(8)
          textFormat: Text.PlainText; elide: Text.ElideRight; verticalAlignment: Text.AlignVCenter
          text: root.title || strings.t("nothing")
          color: "#2a2a2a"; font.family: "cursive"; font.pixelSize: Style.font.subtitle
        }
      }
      Rectangle {
        x: Style.space(12); y: Style.space(62)
        width: parent.width - Style.space(24); height: Style.space(50)
        radius: height / 2; color: "#10262e"; border.color: "#1d4a50"; border.width: 2
        Repeater {
          model: 2
          Item {
            id: reel
            x: index === 0 ? Style.space(14) : parent.width - width - Style.space(14)
            anchors.verticalCenter: parent.verticalCenter
            width: Style.space(34); height: width
            Rectangle { anchors.fill: parent; radius: width / 2; color: "transparent"; border.color: "#eef0f6"; border.width: 2 }
            Repeater {
              model: 3
              Rectangle { anchors.centerIn: parent; width: parent.width - Style.space(6); height: Style.space(3); rotation: index * 60; color: "#eef0f6" }
            }
            RotationAnimator on rotation { from: 0; to: 360; duration: 3000; loops: Animation.Infinite; running: root.animating }
          }
        }
        Text {
          anchors.centerIn: parent
          textFormat: Text.PlainText
          text: root.fmt(root.pos) + " / " + root.fmt(root.dur)
          color: "#ffd166"; font.family: "monospace"; font.pixelSize: Style.font.bodySmall
        }
      }
    }
  }

  Component {
    id: islandSkin
    Rectangle {
      width: parent ? parent.width : 0
      height: Style.space(84)
      radius: Style.space(24)
      color: "black"
      border.color: Qt.rgba(1, 1, 1, 0.14)
      border.width: 1
      Row {
        anchors.fill: parent
        anchors.margins: Style.space(14)
        spacing: Style.space(12)
        Art { width: parent.height; height: width; radius: Style.space(12) }
        Titles { width: parent.width - parent.height - Style.space(12); align: Text.AlignLeft; anchors.verticalCenter: parent.verticalCenter }
      }
    }
  }

  Component {
    id: orbitSkin
    Item {
      width: parent ? parent.width : 0
      height: Style.space(184)
      Canvas {
        id: ring
        anchors.centerIn: parent
        width: Style.space(170); height: width
        property real p: root.dur > 0 ? Math.min(1, root.pos / root.dur) : 0
        onPChanged: requestPaint()
        onPaint: {
          var ctx = getContext("2d")
          ctx.reset()
          ctx.lineWidth = 6
          ctx.strokeStyle = "rgba(255,255,255,0.18)"
          ctx.beginPath(); ctx.arc(width / 2, height / 2, width / 2 - 6, 0, Math.PI * 2); ctx.stroke()
          ctx.strokeStyle = String(Commons.Color.accent)
          ctx.beginPath(); ctx.arc(width / 2, height / 2, width / 2 - 6, -Math.PI / 2, -Math.PI / 2 + Math.PI * 2 * p); ctx.stroke()
        }
      }
      Art { anchors.centerIn: parent; width: Style.space(116); height: width; radius: width / 2 }
    }
  }

  Component {
    id: edgeSkin
    Rectangle {
      width: parent ? parent.width : 0
      height: Style.space(64)
      radius: Style.space(8)
      color: Style.normalFillFor(root.fg, Commons.Color.accent)
      Rectangle { width: Style.space(4); height: parent.height; radius: Style.space(2); color: Commons.Color.accent }
      Row {
        anchors.fill: parent
        anchors.leftMargin: Style.space(14); anchors.rightMargin: Style.space(8); anchors.topMargin: Style.space(8); anchors.bottomMargin: Style.space(8)
        spacing: Style.space(10)
        Art { width: parent.height; height: width; radius: Style.space(6) }
        Titles { width: parent.width - parent.height - Style.space(10); align: Text.AlignLeft; anchors.verticalCenter: parent.verticalCenter }
      }
    }
  }
}
