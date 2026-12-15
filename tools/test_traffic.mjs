import assert from "node:assert/strict"
import { readFileSync } from "node:fs"
import { runInNewContext } from "node:vm"
import test from "node:test"

const source = readFileSync(new URL("../widgets/net-traffic/traffic.js", import.meta.url), "utf8")
assert.match(source, /^\.pragma library\b/)
const { routeOf, countersOf, rate } = runInNewContext(
    source.replace(/^\.pragma library\b/, "") + "\n;({ routeOf, countersOf, rate })", {}
)
const header = "Iface Destination Gateway Flags RefCnt Use Metric Mask MTU Window IRTT\n"
function row(name, metric, flags = "0003", mask = "00000000", destination = "00000000") {
    return [name, destination, "0101A8C0", flags, 0, 0, metric, mask, 0, 0, 0].join("\t") + "\n"
}

test("prefer the first live default at the lowest metric, including direct routes", () => {
    assert.equal(routeOf(header + row("a", 80) + row("link", 0, "0001") + row("b", 0)), "link")
    assert.equal(routeOf(header + "\n   " + row("tun0", 2, "0005") + row("wifi", 20)), "tun0")
    assert.equal(routeOf(header + row("wifi", 100) + row("eth0", 2)), "eth0")
})
test("the first line is always a header, even when it resembles data", () => {
    assert.equal(routeOf(row("header", 0) + row("ok", 99)), "ok")
    assert.equal(routeOf(row("header", 0)), "")
})
test("a prefix starting at zero is not the IPv4 default", () => {
    assert.equal(routeOf(header + row("prefix", 0, "0003", "00000080") + row("ok", 99)), "ok")
    assert.equal(routeOf(header + row("other", 0, "0003", "00000000", "00000001")), "")
})
test("skip routes that are down, rejected or malformed", () => {
    for (const flags of ["0000", "0002", "0201", "0203", "0003oops", "0x01"]) {
        assert.equal(routeOf(header + row("bad", 0, flags) + row("ok", 99)), "ok", flags)
    }
    assert.equal(routeOf(header + "bad 00000000 00000000 0001 0 0 0\n" + row("ok", 55)), "ok")
})
test("invalid metrics cannot poison the minimum", () => {
    for (const value of ["-1", "1e1", "oops", "0x02", "3.1", "9".repeat(330)]) {
        assert.equal(routeOf(header + row("bad", value) + row("ok", 90)), "ok", value)
    }
})
test("empty and long tables, rates and counters", () => {
    for (const text of [null, "", header, header + row("down", 0, "0000")]) assert.equal(routeOf(text), "")
    const many = Array.from({length: 2048}, (_, i) => row("eth" + i, 2048 - i)).join("")
    assert.equal(routeOf(header + many + row("end", 0)), "end")
    assert.equal(countersOf(" wifi: 100 0 0 0 0 0 0 0 200 0", "wifi").tx, 200)
    assert.equal(rate(2048, false).join(" "), "2.0 KB/s")
})
