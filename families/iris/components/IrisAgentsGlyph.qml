pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Shapes

// Overlapping sessions. A single ink keeps the prompt legible on an inverted tab.
Item {
    id: root
    required property color ink
    implicitWidth: 24
    implicitHeight: implicitWidth

    Shape {
        anchors.centerIn: parent
        width: 24
        height: 24
        scale: Math.min(root.width, root.height) / 24
        preferredRendererType: Shape.CurveRenderer

        ShapePath {
            strokeColor: root.ink
            strokeWidth: 2
            capStyle: ShapePath.RoundCap
            joinStyle: ShapePath.RoundJoin
            fillColor: "transparent"
            PathSvg { path: "M6.5 3.25 H18.5 Q22 3.25 22 6.75 V15" }
        }
        ShapePath {
            strokeColor: root.ink
            strokeWidth: 2
            fillColor: Qt.alpha(root.ink, 0.12)
            PathSvg { path: "M5 7.25 H15 Q18 7.25 18 10.25 V17.75 Q18 20.75 15 20.75 H5 Q2 20.75 2 17.75 V10.25 Q2 7.25 5 7.25 Z" }
        }
        ShapePath {
            strokeColor: root.ink
            strokeWidth: 2
            capStyle: ShapePath.RoundCap
            joinStyle: ShapePath.RoundJoin
            fillColor: "transparent"
            PathSvg { path: "M6 11.6 L8.5 14 L6 16.4 M11 16.4 H14" }
        }
    }
}
