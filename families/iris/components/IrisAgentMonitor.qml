pragma Singleton
pragma ComponentBehavior: Bound

import QtQuick
import Quickshell
import Quickshell.Io
import qs
import qs.services

// Every visible panel holds one reference. A hidden resident Island page owns none.
Singleton {
    id: root
    property var holders: []
    readonly property int viewers: holders.length
    function watch(item, active: bool): void {
        const next = root.holders.filter(v => v && v !== item)
        if (active) next.push(item)
        root.holders = next
    }
    readonly property bool wanted: root.viewers > 0 && !GlobalStates.screenLocked
    property var rows: []
    property string request: ""
    property bool loaded: false
    property bool failed: false
    property bool partial: false
    readonly property bool es: Translation.languageCode.toLowerCase().startsWith("es")
    function say(en: string, spanish: string): string { return root.es ? spanish : en }
    function number(n: real, places: int): string {
        const plain = n.toFixed(places)
        return root.es ? plain.replace(".", ",") : plain
    }
    function cpu(value): string { return value == null ? "—" : number(value, 1) + " %" }
    function memory(kib): string {
        if (kib == null) return "—"
        return kib >= 1048576 ? number(kib / 1048576, 2) + " GiB" : number(kib / 1024, 0) + " MiB"
    }
    function age(sec: int): string {
        if (sec < 60) return sec + " s"
        if (sec < 3600) return Math.floor(sec / 60) + " min"
        if (sec >= 86400) return Math.floor(sec / 86400) + " d " + Math.floor(sec / 3600) % 24 + " h"
        return Math.floor(sec / 3600) + " h " + Math.floor(sec / 60) % 60 + " m"
    }
    function reset(): void {
        root.rows = []
        root.loaded = false
        root.partial = false
    }
    function receive(line: string): void {
        if (!root.wanted || !line) return
        try {
            const sample = JSON.parse(line)
            const prev = new Map(root.rows.map(r => [r.key, r.points]))
            root.rows = sample.rows.map(r => {
                const points = prev.get(r.key) ?? []
                r.points = r.cpu == null ? [] : points.slice(-29).concat([r.cpu])
                return r
            })
            root.failed = !!sample.error
            root.partial = !!sample.partial
            root.loaded = true
        } catch (e) {
            root.reset()
            root.failed = true
        }
    }
    onWantedChanged: {
        retry.stop()
        root.failed = false
        if (!root.wanted) root.reset()
        reader.running = root.wanted
    }
    Timer {
        id: retry
        interval: 5000
        onTriggered: if (root.wanted) reader.running = true
    }
    Process {
        id: reader
        command: ["nice", "-n", "12", "python3", "-I", "-B", Quickshell.shellPath("modules/iris/components/iris_agents.py")]
        stdout: SplitParser { onRead: data => root.receive(data) }
        onExited: {
            if (!root.wanted) return
            root.reset()
            root.failed = true
            retry.restart()
        }
    }
}
