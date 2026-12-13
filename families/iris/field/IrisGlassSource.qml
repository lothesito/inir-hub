pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Effects
import Quickshell
import qs.services
import qs.modules.iris.components
import qs.modules.iris.style

Item {
    id: root

    property var screen: null
    // A window that stops a live wallpaper while it rests (IrisGlassPane) says so; the chassis's copy always plays.
    property bool live: true
    width: root.screen?.width ?? 0
    height: root.screen?.height ?? 0
    readonly property bool ready: view.ready && root.texture !== null
    // A mapped scene already has a filtered texture at the lens resolution. Keep the
    // resampling pass for plain images, whose filtering can differ even at the same size.
    readonly property bool direct: IrisStyle.liquidGlass && IrisStyle.glassBlurAmount === 0
        && IrisStyle.glassSaturation === 0 && Wallpapers.desktopSaturation === 0 && Wallpapers.desktopContrast === 0
        && (view.glyphTextureReady || (view.needsMap && view.mipmapped
            && view.decodeSize.width === root.kept.width && view.decodeSize.height === root.kept.height))
    readonly property Item texture: root.direct ? root.clearTexture : frost.item
    // The same picture before the blur: a body materialises by going from this to the blurred one (`frost`).
    readonly property Item clearTexture: view.textureItem

    // Hidden by opacity, not visibility: a hidden subtree never renders a video frame into the texture.
    opacity: 0

    // A light blur keeps more of the picture than half of it holds.
    readonly property int grain: IrisStyle.liquidGlass && IrisStyle.glassBlurMax < 8 ? 1 : 2
    readonly property size kept: Qt.size(Math.max(1, Math.round(root.width / root.grain)), Math.max(1, Math.round(root.height / root.grain)))

    IrisWallpaperView {
        id: view
        anchors.fill: parent
        screen: root.screen
        // Never spin a second video decoder when the compositor owns glass blur; under wallpaper glass cap at 15 fps.
        live: root.live && !IrisStyle.glassCompositor
        decodeFps: 15
        provideTexture: true
        decodeSize: Qt.size(Math.max(1, Math.round((root.screen?.width ?? root.width) / root.grain)),
            Math.max(1, Math.round((root.screen?.height ?? root.height) / root.grain)))
    }

    Loader {
        id: frost
        anchors.fill: parent
        active: view.ready && !root.direct
        visible: false
        sourceComponent: MultiEffect {
            anchors.fill: parent
            layer.enabled: true
            layer.textureSize: root.kept
            layer.mipmap: IrisStyle.liquidGlass
            layer.smooth: true
            source: root.clearTexture
            autoPaddingEnabled: false
            blurEnabled: IrisStyle.glassBlurAmount > 0
            // MultiEffect sizes its blur chain by blurMax, but mixes the levels by blur * blurMax.
            // With no padding, drop only zero-weight levels. Keep Liquid's own radius unchanged.
            readonly property real radiusPx: Math.fround(IrisStyle.glassBlurAmount) * IrisStyle.glassBlurMax
            blurMax: IrisStyle.liquidGlass || !blurEnabled || IrisStyle.glassBlurMax !== 48 ? IrisStyle.glassBlurMax
                : radiusPx <= 15 ? 16 : radiusPx <= 28 ? 32 : 48
            blur: blurMax === IrisStyle.glassBlurMax ? IrisStyle.glassBlurAmount : radiusPx / blurMax
            saturation: Math.max(-1, Math.min(1, IrisStyle.glassSaturation + Wallpapers.desktopSaturation))
            contrast: Wallpapers.desktopContrast
        }
    }
}
