pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Layouts
import qs.modules.common.widgets
import qs.modules.iris.style
import qs.modules.iris.components

Item {
    id: root
    required property bool active
    property bool island: false
    property bool desktop: false
    property color ink: IrisStyle.text
    property color muted: IrisStyle.textSecondary
    property color tint: IrisStyle.accent
    property real d: IrisStyle.density
    signal back()
    signal expandAgent(string key)
    property string order: "cpu"
    property string selected: ""
    property bool all: false
    readonly property bool watching: visible && active
    readonly property var monitor: IrisAgentMonitor
    readonly property var rows: monitor.rows
    readonly property var sorted: rows.slice().sort((a,b) =>
        ((b[root.order] ?? -1) - (a[root.order] ?? -1)) || a.pid - b.pid)
    readonly property var shown: island && !all ? sorted.slice(0, 3) : sorted
    readonly property int groupCount: rows.filter(r => r.group).length
    readonly property int position: rows.findIndex(r => r.key === root.selected)
    readonly property var agent: position >= 0 ? rows[position] : null
    readonly property bool detail: !!agent && !desktop
    readonly property bool tight: desktop && height < 164 * d
    readonly property bool tiny: desktop && (height < 115 * d || width < 175 * d)
    readonly property bool available: rows.length > 0 && !monitor.failed
    readonly property string title: say("Agents", "Agentes")
    function say(en: string, es: string): string { return IrisAgentMonitor.say(en, es) }
    function selectStep(step: int): void {
        if (rows.length) selected = rows[(Math.max(0, position) + rows.length + step) % rows.length].key
    }
    function reconcile(): void {
        if (!monitor.loaded || !watching) return
        if (island && monitor.request) {
            selected = monitor.request
            monitor.request = ""
        }
        if (position < 0) selected = desktop && rows.length ? rows[0].key : ""
    }
    onRowsChanged: Qt.callLater(reconcile)
    Connections {
        target: IrisAgentMonitor
        function onRequestChanged(): void { if (root.island) Qt.callLater(root.reconcile) }
    }
    onWatchingChanged: {
        IrisAgentMonitor.watch(root, watching)
        if (watching) Qt.callLater(reconcile)
    }
    Component.onCompleted: {
        IrisAgentMonitor.watch(root, watching)
        Qt.callLater(reconcile)
    }
    Component.onDestruction: IrisAgentMonitor.watch(root, false)
    implicitHeight: desktop ? 218 * d : layout.implicitHeight
    objectName: desktop ? "agentDesktop" : island ? "agentIsland" : "agentCard"

    component Caption: IrisText {
        font.pixelSize: IrisStyle.typeFootnote
        color: root.muted
        elide: Text.ElideRight
    }
    component Mark: Image {
        id: mark
        required property var entry
        Layout.preferredWidth: Math.round((root.desktop && root.tight ? 24 : 30) * root.d)
        Layout.preferredHeight: Layout.preferredWidth
        sourceSize.width: 96
        sourceSize.height: 96
        mipmap: true
        source: {
            switch (entry?.provider) {
            case "Claude":
            case "Claude Code": return "agent-claude.svg"
            case "Codex": return "agent-codex.svg"
            case "OpenCode": return "agent-opencode.svg"
            default: return ""
            }
        }
        Loader {
            anchors.centerIn: parent
            width: parent.width * .8
            height: width
            active: !!mark.entry && (mark.status === Image.Null || mark.status === Image.Error)
            sourceComponent: IrisAgentsGlyph { ink: root.tint }
        }
    }
    component Arrow: IrisIconButton {
        implicitWidth: Math.round((root.desktop && root.tight ? 26 : 32) * root.d)
        implicitHeight: implicitWidth
        foreground: root.ink
        Accessible.name: tooltip
    }
    component Stat: RowLayout {
        property string title
        property string value
        property string glyph
        Layout.fillWidth: true
        spacing: 8 * root.d
        MaterialSymbol { text: parent.glyph; iconSize: Math.round(17 * root.d); color: root.tint }
        Caption { Layout.fillWidth: true; text: parent.title; font.pixelSize: IrisStyle.typeMeta }
        IrisText { text: parent.value; color: root.ink; font.weight: Font.DemiBold }
    }

    ColumnLayout {
        id: layout
        width: root.width
        height: root.desktop ? root.height : implicitHeight
        spacing: (root.tight ? 3 : 9) * root.d
        RowLayout {
            Layout.fillWidth: true
            spacing: 7 * root.d
            Arrow {
                objectName: "agentsBack"
                visible: !root.desktop && (root.detail || !root.island || root.all)
                materialIcon: "arrow_back"
                tooltip: root.say("Go back", "Volver")
                onClicked: {
                    if (root.detail) root.selected = ""
                    else if (root.island) root.all = false
                    else root.back()
                }
            }
            Mark { visible: !!root.agent && !root.tiny; entry: root.agent }
            IrisAgentsGlyph {
                visible: !root.agent && !root.tiny
                ink: root.tint
                implicitWidth: Math.round(24 * root.d)
            }
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 1
                IrisText {
                    objectName: "agentName"
                    Layout.fillWidth: true
                    text: root.agent?.name ?? root.title
                    color: root.ink
                    font.pixelSize: root.tight ? IrisStyle.typeMeta : IrisStyle.typeHeadline
                    font.weight: Font.DemiBold
                    elide: Text.ElideRight
                    TapHandler {
                        enabled: root.desktop && !!root.agent
                        onTapped: root.expandAgent(root.selected)
                    }
                    HoverHandler { enabled: root.desktop; cursorShape: Qt.PointingHandCursor }
                }
                Caption {
                    Layout.fillWidth: true
                    visible: root.available && !root.tight
                    text: root.agent ? (root.agent.group ? root.say("T3 group", "Grupo de T3") : "Claude Code")
                        + "  ·  PID " + root.agent.pid : "Claude  " + (root.rows.length - root.groupCount)
                        + "    ·    " + root.say("T3 groups", "Grupos de T3") + "  " + root.groupCount
                }
            }
            Arrow {
                visible: root.desktop
                objectName: "agentExit"
                materialIcon: "monitor_heart"
                tooltip: root.say("Show vitals", "Ver signos vitales")
                onClicked: root.back()
            }
        }
        Caption {
            visible: !root.available
            Layout.fillWidth: true
            Layout.preferredHeight: 52 * root.d
            verticalAlignment: Text.AlignVCenter
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.WordWrap
            text: root.monitor.failed || root.monitor.partial ? root.say("Read failed. Retrying…", "Error de lectura. Reintentando…")
                : !root.monitor.loaded ? root.say("Reading…", "Leyendo…")
                : root.say("No Claude or T3 sessions", "Sin sesiones de Claude ni T3")
        }
        IrisSegmented {
            id: tabs
            objectName: "agentSort"
            visible: !root.desktop && !root.detail && root.available
            Layout.fillWidth: true
            Layout.preferredHeight: Math.round(34 * root.d)
            accessibleName: root.say("Sort by", "Ordenar por")
            options: [{value:"cpu", label:"CPU"}, {value:"ram", label:"RAM"},
                {value:"age", label:root.say("Uptime", "Abierto")}]
            current: root.order
            onPicked: value => root.order = value
        }
        ListView {
            id: list
            objectName: "agentList"
            visible: tabs.visible
            Layout.fillWidth: true
            Layout.preferredHeight: rowHeight * Math.min(7, count)
            readonly property int rowHeight: Math.round(44 * root.d)
            clip: true
            interactive: contentHeight > height
            boundsBehavior: Flickable.StopAtBounds
            model: visible ? root.shown.length : 0
            delegate: IrisButton {
                id: row
                required property int index
                readonly property var entry: root.shown[index] ?? null
                objectName: "agentRow" + index
                width: list.width
                height: list.rowHeight
                quiet: true
                property string pressedKey
                onPressed: pressedKey = entry?.key ?? ""
                onClicked: root.selected = pressedKey || entry?.key || ""
                readonly property string value: !entry ? "" : root.order === "cpu" ? root.monitor.cpu(entry.cpu)
                    : root.order === "ram" ? root.monitor.memory(entry.ram) : root.monitor.age(entry.age)
                Accessible.name: (entry?.name ?? "") + " " + value
                RowLayout {
                    anchors.fill: parent
                    anchors.margins: 3 * root.d
                    spacing: 7 * root.d
                    Mark { entry: row.entry }
                    IrisText {
                        Layout.fillWidth: true
                        text: row.entry?.name ?? ""
                        elide: Text.ElideRight
                        font.pixelSize: IrisStyle.typeMeta
                        font.weight: Font.DemiBold
                    }
                    IrisAgentSpark {
                        visible: list.width >= 286 * root.d
                        Layout.preferredWidth: Math.min(98 * root.d, list.width * .22)
                        Layout.preferredHeight: 22 * root.d
                        samples: row.entry?.points ?? []
                        tint: root.tint
                    }
                    IrisText {
                        Layout.minimumWidth: Math.round(78 * root.d)
                        text: row.value
                        horizontalAlignment: Text.AlignRight
                        font.pixelSize: IrisStyle.typeMeta
                        font.weight: Font.DemiBold
                    }
                    MaterialSymbol { text: "chevron_right"; iconSize: Math.round(15 * root.d); color: root.muted }
                }
            }
        }
        IrisButton {
            visible: tabs.visible && root.island && !root.all && root.rows.length > 3
            objectName: "agentsShowAll"
            Layout.fillWidth: true
            implicitHeight: Math.round(34 * root.d)
            text: root.say("View all", "Ver todos") + "  ·  " + root.rows.length
            onClicked: root.all = true
        }
        Loader {
            Layout.fillWidth: true
            Layout.fillHeight: root.desktop
            Layout.preferredHeight: item?.implicitHeight ?? 0
            active: !!root.agent
            visible: active
            sourceComponent: ColumnLayout {
                readonly property var entry: root.agent
                readonly property var values: entry?.points ?? []
                readonly property int n: values.length
                readonly property real mean: n ? values.reduce((a,b) => a+b, 0) / n : 0
                id: summary
                spacing: (root.tight ? 2 : 9) * root.d
                RowLayout {
                    Layout.fillWidth: true
                    ColumnLayout {
                        spacing: 0
                        Caption {
                            visible: !root.desktop
                            text: root.say("Average CPU", "CPU media") + "  ·  " + (summary.n * 2) + " s"
                        }
                        IrisText {
                            color: root.ink
                            font.pixelSize: Math.round((root.tiny ? 16 : root.tight ? 21 : 30) * root.d)
                            font.weight: IrisStyle.figureWeight
                            text: root.monitor.cpu(root.desktop ? summary.entry?.cpu : summary.n ? summary.mean : null)
                        }
                    }
                    Item { Layout.fillWidth: true }
                    Caption {
                        visible: !root.tiny
                        horizontalAlignment: Text.AlignRight
                        text: root.desktop ? "CPU" : root.say("Peak", "Pico") + "  ·  2 s\n"
                            + root.monitor.cpu(summary.n ? Math.max(...summary.values) : null)
                    }
                }
                IrisAgentSpark {
                    Layout.fillWidth: true
                    Layout.fillHeight: root.desktop
                    Layout.preferredHeight: (root.desktop ? 44 : 85) * root.d
                    Layout.minimumHeight: 0
                    visible: !root.tiny
                    large: true
                    tint: root.tint
                    samples: summary.values
                    Caption {
                        anchors.centerIn: parent
                        visible: summary.n < 2 && parent.height > implicitHeight
                        text: root.say("Collecting samples…", "Tomando muestras…")
                    }
                }
                RowLayout {
                    Layout.fillWidth: true
                    visible: root.desktop && !root.tiny
                    Caption { text: "RAM  " + root.monitor.memory(summary.entry?.ram); color: root.ink }
                    Item { Layout.fillWidth: true }
                    Caption { text: root.monitor.age(summary.entry?.age ?? 0); color: root.ink }
                }
                Stat {
                    visible: !root.desktop
                    glyph: "memory"
                    title: root.say("Proportional RAM", "RAM proporcional")
                    value: root.monitor.memory(summary.entry?.ram)
                }
                Stat {
                    visible: !root.desktop
                    glyph: "schedule"
                    title: root.say("Open for", "Abierto hace")
                    value: root.monitor.age(summary.entry?.age ?? 0)
                }
                Stat {
                    visible: !root.desktop
                    glyph: "account_tree"
                    title: root.say("Processes", "Procesos")
                    value: String(summary.entry?.count ?? 0)
                }
            }
        }
        RowLayout {
            visible: root.desktop && root.available
            Layout.fillWidth: true
            spacing: 4 * root.d
            Arrow {
                objectName: "agentPrev"
                materialIcon: "chevron_left"; tooltip: root.say("Previous agent", "Agente anterior")
                enabled: root.rows.length > 1
                onClicked: root.selectStep(-1)
            }
            Item { Layout.fillWidth: true }
            Repeater {
                model: root.desktop && root.rows.length * 11 * root.d < root.width - 84 * root.d ? root.rows.length : 0
                Rectangle {
                    required property int index
                    implicitWidth: (root.position === index ? 15 : 5) * root.d
                    implicitHeight: 5 * root.d
                    color: root.position === index ? root.tint : Qt.alpha(root.ink, .32)
                    radius: height/2
                    Behavior on implicitWidth { NumberAnimation { duration: IrisStyle.duration(145) } }
                }
            }
            Caption {
                visible: root.desktop && root.rows.length * 11 * root.d >= root.width - 84 * root.d
                text: (root.position+1) + " / " + root.rows.length
            }
            Item { Layout.fillWidth: true }
            Arrow {
                objectName: "agentNext"
                materialIcon: "chevron_right"; tooltip: root.say("Next agent", "Agente siguiente")
                enabled: root.rows.length > 1
                onClicked: root.selectStep(1)
            }
        }
        Caption {
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            visible: !root.desktop && root.available
            text: root.monitor.partial ? root.say("Some processes are unavailable", "Faltan datos de algunos procesos")
                : root.order === "ram" || root.detail ? root.say("RAM (PSS) every 20 s. 100% CPU = one core.", "RAM (PSS) cada 20 s. 100 % de CPU = un núcleo.")
                : root.order === "age" ? root.say("Time since launch, including idle time.", "Tiempo abierto, incluidas las pausas.")
                : root.say("100% CPU = one core. Last minute while open.", "100 % de CPU = un núcleo. Último minuto visible.")
        }
    }
}
