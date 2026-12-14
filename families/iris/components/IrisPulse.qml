pragma ComponentBehavior: Bound

import QtQuick
import qs.modules.common.widgets
import qs.modules.iris.style

// A mark that breathes (recording, an app asking for attention): opacity 1 → 0.35 → 1 on a sine, drawn through
// LiveLayer so it does not repaint the whole chassis every frame. The level comes from the wall clock, not an
// animation of its own: two InOutSine halves between 1 and 0.35 are exactly this cosine, and the copy in place and
// the one in its own surface stay in phase across a hand-off.
Item {
    id: root
    property color color: IrisStyle.danger
    property real radius: Math.min(width, height) / 2
    property real borderWidth: 0
    property color borderColor: "transparent"
    property bool pulsing: true
    property int halfPeriod: 700
    property bool samplePulse: false
    // `visible` is effective visibility: a hidden mark (nothing recording, a Dock dot of a closed app) must not keep
    // a pulse running, or the host window redraws at the display rate for nothing.
    readonly property bool breathing: root.pulsing && root.visible && IrisStyle.motionEnabled

    // An idle dock dot needs a rectangle, not a host-window callback every frame.
    Loader {
        anchors.fill: parent
        active: root.visible
        sourceComponent: root.breathing ? animatedMark : mark
    }
    Component {
        id: animatedMark
        LiveLayer {
            live: root.breathing
            content: mark
        }
    }

    Component {
        id: mark
        Rectangle {
            id: face
            property bool drawing: false
            antialiasing: true
            radius: root.radius
            color: root.color
            border.width: root.borderWidth
            border.color: root.borderColor
            function level(): real {
                return 0.675 + 0.325 * Math.cos(2 * Math.PI * (Date.now() % (2 * root.halfPeriod)) / (2 * root.halfPeriod))
            }
            opacity: 1
            readonly property bool ticking: face.drawing && root.breathing
            onTickingChanged: face.opacity = face.ticking ? face.level() : 1
            FrameAnimation {
                running: face.ticking && !root.samplePulse
                onTriggered: face.opacity = face.level()
            }
            // A small activity mark can repaint the entire chassis until LiveLayer
            // detaches. Sample the same wall-clock pulse, including during handoff.
            Timer {
                running: face.ticking && root.samplePulse
                interval: 16
                repeat: true
                onTriggered: face.opacity = face.level()
            }
        }
    }
}
