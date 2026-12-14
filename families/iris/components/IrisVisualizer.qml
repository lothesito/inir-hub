pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Shapes
import qs.services
import qs.modules.common
import qs.modules.common.widgets
import qs.modules.iris.style

// What plays, drawn from the shared cava reading: one look everywhere it shows (the resting Island, its player page,
// the Visualizer bubble), chosen in Now Playing › Visualizer. Nothing runs while it is hidden or silent.
Item {
    id: root
    property bool running: false
    property color tint: IrisStyle.text
    property real barHeight: 16 * IrisStyle.density
    property string style: IrisStyle.visualizerStyle
    property int bars: IrisStyle.visualizerBars
    readonly property real d: IrisStyle.density
    readonly property bool radial: root.style === "ring"
    readonly property real unit: 3 * root.d
    readonly property real gap: 2 * root.d
    readonly property real dot: Math.max(root.unit, Math.round(root.barHeight * 0.34))

    implicitHeight: root.barHeight
    implicitWidth: root.radial ? root.barHeight
        : root.style === "dots" ? root.bars * root.dot + (root.bars - 1) * root.gap
        : root.style === "wave" ? root.bars * 5 * root.d
        : root.bars * root.unit + (root.bars - 1) * root.gap

    // Inside the chassis, once it is still around the bars, they draw in a surface of their own (LiveLayer):
    // at 60 Hz here they repainted the whole output and Niri recomposed it (the edge bubble alone: ~9 points of
    // Niri's GPU). Anywhere else (Settings, previews, the lock) they draw in place.
    // The outer item still supplies its implicit size to the island. No window
    // callback, delegates or Cava subscription for an invisible face.
    Loader {
        anchors.fill: parent
        active: root.visible
        sourceComponent: root.running ? liveBars : bars
    }
    Component {
        id: liveBars
        LiveLayer {
            live: root.running
            content: bars
        }
    }

    Component {
        id: bars
        Item {
            id: face
            property bool drawing: false
            readonly property bool listening: root.running && face.drawing && face.visible
            property var levels: []
            CavaProcess {
                id: cava
                active: face.listening
                // One sample publishes points and its normalization ceiling separately.
                onPointsChanged: if (face.listening) Qt.callLater(face.refresh)
                onNormalizationCeilingChanged: if (face.listening) Qt.callLater(face.refresh)
            }
            onListeningChanged: {
                if (face.listening) Qt.callLater(face.refresh)
                else face.levels = []
            }
            readonly property int bands: Math.max(1, root.bars)
            onBandsChanged: if (face.listening) Qt.callLater(face.refresh)
            Component.onCompleted: if (face.listening) Qt.callLater(face.refresh)
            function refresh(): void {
                if (!face.listening) return
                const n = face.bands
                const pts = cava.points ?? []
                const count = pts.length
                const ceiling = Math.max(1, cava.normalizationCeiling)
                const per = count / n
                const prev = face.levels
                const out = []
                let changed = prev.length !== n
                const rest = count ? null : [0.45, 0.8, 0.6, 0.9, 0.5]
                // Each band starts at the previous boundary. If there are fewer
                // bins than bands, reuse a bin without moving that boundary.
                let from = 0
                for (let i = 0; i < n; ++i) {
                    const end = Math.floor((i + 1) * per)
                    let peak = 0
                    if (count) {
                        const limit = end > from ? end : from + 1
                        for (let k = from; k < limit; ++k) {
                            const value = pts[k]
                            if (value > peak) peak = value
                        }
                    }
                    from = end
                    const level = count ? Math.min(1, peak / ceiling) : rest[i % rest.length]
                    if (level !== prev[i]) changed = true
                    out[i] = level
                }
                if (changed) face.levels = out
            }

            // Follow the audio clock, not the monitor. Retargeting a NumberAnimation on
            // every sample kept a 240 Hz display presenting four frames per 60 Hz sample.
            // Sample the same OutCubic response once per input. Only run the tail timer
            // when the next sample hasn't arrived (a held note, silence or a pause).
            property var displayed: []
            property var origin: []
            property real started: 0
            property real lastStep: 0
            readonly property int responseMs: IrisStyle.duration(90)
            function advance(now: real): void {
                const t = Math.max(0, Math.min(1, (now - face.started) / Math.max(1, face.responseMs)))
                face.lastStep = now
                if (t >= 1 || face.responseMs <= 0) {
                    face.displayed = face.levels
                    tail.stop()
                    return
                }
                const mix = 1 - (1 - t) * (1 - t) * (1 - t)
                const from = face.origin
                const to = face.levels
                const values = []
                for (let i = 0; i < to.length; ++i)
                    values[i] = from[i] + (to[i] - from[i]) * mix
                face.displayed = values
            }
            onResponseMsChanged: {
                if (face.responseMs <= 0 && tail.running) {
                    tail.stop()
                    face.displayed = face.levels
                }
            }
            onLevelsChanged: {
                const now = Date.now()
                if (!face.listening || face.responseMs <= 0 || root.style === "wave"
                        || face.displayed.length !== face.levels.length) {
                    tail.stop()
                    face.displayed = face.levels
                    face.lastStep = now
                    return
                }
                face.origin = face.displayed
                // A new attack after a long silence must still ease in.
                face.started = now - Math.max(1, Math.min(24, now - face.lastStep))
                face.advance(now)
                if (face.displayed !== face.levels) {
                    tail.interval = 24
                    tail.restart()
                }
            }
            Timer {
                id: tail
                repeat: true
                interval: 24
                onTriggered: {
                    interval = 16
                    face.advance(Date.now())
                }
            }

            // Capsules (centred) and Rise (from the baseline).
            Row {
                visible: root.style === "capsules" || root.style === "rise"
                anchors.fill: parent
                spacing: root.gap
                Repeater {
                    model: root.style === "capsules" || root.style === "rise" ? root.bars : 0
                    Item {
                        id: lane
                        required property int index
                        width: root.unit
                        height: face.height
                        Rectangle {
                            width: parent.width
                            radius: root.style === "rise" ? Math.min(root.unit / 2, root.d) : width / 2
                            color: root.tint
                            y: root.style === "rise" ? lane.height - height : Math.round((lane.height - height) / 2)
                            height: Math.max(root.unit, (face.displayed[lane.index] ?? 0) * lane.height)
                        }
                    }
                }
            }

            // Dots: one per band, swelling with it.
            Row {
                visible: root.style === "dots"
                anchors.verticalCenter: parent.verticalCenter
                spacing: root.gap
                Repeater {
                    model: root.style === "dots" ? root.bars : 0
                    Rectangle {
                        required property int index
                        width: root.dot
                        height: width
                        radius: IrisStyle.capsule(width)
                        color: root.tint
                        scale: 0.4 + 0.6 * (face.displayed[index] ?? 0)
                        opacity: 0.55 + 0.45 * (face.levels[index] ?? 0)
                    }
                }
            }

            // Wave: one line through the bands, mirrored about the middle.
            Shape {
                visible: root.style === "wave"
                anchors.fill: parent
                preferredRendererType: Shape.CurveRenderer
                ShapePath {
                    strokeColor: root.tint
                    strokeWidth: Math.max(1.5, 1.6 * root.d)
                    fillColor: "transparent"
                    capStyle: ShapePath.RoundCap
                    joinStyle: ShapePath.RoundJoin
                    PathPolyline {
                        path: {
                            if (root.style !== "wave") return []
                            const n = face.levels.length
                            if (n === 0) return [Qt.point(0, face.height / 2), Qt.point(face.width, face.height / 2)]
                            const w = Math.max(1, face.width)
                            const mid = face.height / 2
                            const amp = Math.max(0, mid - root.d)
                            const steps = Math.max(12, n * 6)
                            const out = []
                            for (let s = 0; s <= steps; s++) {
                                const t = s / steps
                                const at = t * (n - 1)
                                const i = Math.floor(at)
                                const f = at - i
                                const a = face.levels[i] ?? 0
                                const b = face.levels[Math.min(n - 1, i + 1)] ?? 0
                                const level = a + (b - a) * (0.5 - Math.cos(f * Math.PI) / 2)
                                const edge = Math.sin(t * Math.PI)
                                out.push(Qt.point(t * w, mid + Math.sin(t * Math.PI * n) * amp * Math.max(0.08, level) * edge))
                            }
                            return out
                        }
                    }
                }
            }

            // Ring: spokes around a circle, for a round face.
            Item {
                id: ring
                visible: root.radial
                anchors.centerIn: parent
                width: root.barHeight
                height: width
                readonly property int spokes: Math.max(8, root.bars * 3)
                readonly property real inner: width * 0.22
                readonly property real reach: width / 2 - inner
                Repeater {
                    model: root.radial ? ring.spokes : 0
                    Item {
                        id: spoke
                        required property int index
                        readonly property real level: {
                            const n = face.displayed.length
                            if (n === 0) return 0
                            const at = spoke.index / ring.spokes * n
                            return face.displayed[Math.floor(at) % n] ?? 0
                        }
                        width: ring.width
                        height: ring.height
                        rotation: spoke.index * 360 / ring.spokes
                        Rectangle {
                            x: Math.round((parent.width - width) / 2)
                            width: Math.max(1.5, 1.8 * root.d)
                            radius: IrisStyle.capsule(width)
                            color: root.tint
                            height: Math.max(width, ring.reach * (0.25 + 0.75 * spoke.level))
                            y: parent.height / 2 - ring.inner - height
                        }
                    }
                }
            }
        }
    }
}
