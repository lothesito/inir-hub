pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Shapes
import qs.modules.iris.style

Item {
    id: plot
    property var samples: []
    property color tint: IrisStyle.accent
    property bool large: false
    // Uniform scale with 100% as the minimum ceiling. Never invent samples on first open.
    readonly property real ceiling: Math.max(100, ...samples) * 1.08
    readonly property string line: {
        if (samples.length < 2) return ""
        const step = width / (samples.length - 1)
        return samples.map((v, i) => (i ? "L" : "M") + (i * step).toFixed(1) + " "
            + ((height - 3) * (1 - v / ceiling) + 1).toFixed(1)).join(" ")
    }
    // A Shape derives its implicit dimensions from its paths; never use
    // that feedback to lay out the plot which supplies their coordinates.
    Shape {
        anchors.fill: parent
        preferredRendererType: Shape.CurveRenderer
        ShapePath {
            fillColor: "transparent"
            strokeColor: plot.tint
            strokeWidth: plot.large ? 2 : 1.5
            joinStyle: ShapePath.RoundJoin
            capStyle: ShapePath.RoundCap
            PathSvg { path: plot.line }
        }
        ShapePath {
            strokeWidth: -1
            fillGradient: LinearGradient {
                y1: 0; y2: plot.height
                GradientStop { position: 0; color: Qt.alpha(plot.tint, 0.36) }
                GradientStop { position: 1; color: Qt.alpha(plot.tint, 0) }
            }
            PathSvg { path: plot.line ? plot.line + " L" + plot.width + " " + plot.height + " L0 " + plot.height + " Z" : "" }
        }
    }
}
