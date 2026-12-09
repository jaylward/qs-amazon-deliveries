// Tests for DeliveriesModel.js. Run: TZ=Europe/London node tests/model.test.js
process.env.TZ = "Europe/London"
const fs = require("fs")
const path = require("path")
const vm = require("vm")
const assert = require("assert")

function load() {
  const src = fs.readFileSync(path.join(__dirname, "..", "DeliveriesModel.js"), "utf8").replace(/^\.pragma library/m, "")
  const sandbox = { module: { exports: {} }, Date, Math, String, Number, isNaN }
  vm.runInNewContext(src, sandbox)
  return sandbox.module.exports
}

const M = load()
let failures = 0
const eq = (a, b) => assert.deepStrictEqual(JSON.parse(JSON.stringify(a)), b)
function test(name, fn) {
  try { fn(); console.log("ok   " + name) } catch (e) { failures++; console.log("FAIL " + name + "\n     " + e.message) }
}

// Wednesday 9 December 2026, 21:00 London.
const NOW = new Date(2026, 11, 9, 21, 0).getTime()
const p = (stage, extra) => Object.assign({ stage: stage, title: stage, date: "", dateEnd: "", window: "", deliveredAt: "", url: "u" }, extra || {})

test("timezone is London for these tests", () => {
  assert.strictEqual(new Date("2026-07-01T12:00:00Z").getHours(), 13)
})

test("groups come in stage order with labels, empty groups left out", () => {
  const groups = M.groups([p("delivered"), p("dispatched", { title: "a" }), p("out_for_delivery"), p("dispatched", { title: "b" })])
  eq(groups.map(g => g.label), ["Out for delivery", "Dispatched", "Delivered"])
  eq(groups[1].items.map(i => i.title), ["a", "b"])
})

test("groups of nothing", () => {
  eq(M.groups([]), [])
  eq(M.groups(null), [])
})

test("count on the way leaves out delivered", () => {
  assert.strictEqual(M.countOnTheWay([p("ordered"), p("dispatched"), p("out_for_delivery"), p("delivered")]), 3)
  assert.strictEqual(M.countOnTheWay(null), 0)
})

test("row label: window", () => {
  assert.strictEqual(M.rowLabel(p("out_for_delivery", { date: "2026-12-09", window: "13:15–16:15" }), NOW), "13:15–16:15")
})

test("row label: window on another day names the day", () => {
  assert.strictEqual(M.rowLabel(p("out_for_delivery", { date: "2026-12-08", window: "13:15\u201316:15" }), NOW), "Tue 13:15\u201316:15")
})

test("row label: today and tomorrow", () => {
  assert.strictEqual(M.rowLabel(p("dispatched", { date: "2026-12-09" }), NOW), "Today")
  assert.strictEqual(M.rowLabel(p("dispatched", { date: "2026-12-10" }), NOW), "Tomorrow")
})

test("row label: other days", () => {
  assert.strictEqual(M.rowLabel(p("dispatched", { date: "2026-12-11" }), NOW), "Fri 11 Dec")
})

test("row label: range", () => {
  assert.strictEqual(M.rowLabel(p("ordered", { date: "2026-12-12", dateEnd: "2026-12-15" }), NOW), "12–15 Dec")
  assert.strictEqual(M.rowLabel(p("ordered", { date: "2026-12-30", dateEnd: "2027-01-02" }), NOW), "30 Dec–2 Jan")
})

test("row label: delivered today and yesterday", () => {
  assert.strictEqual(M.rowLabel(p("delivered", { deliveredAt: "2026-12-09T14:31:22+00:00" }), NOW), "Today 14:31")
  assert.strictEqual(M.rowLabel(p("delivered", { deliveredAt: "2026-12-08T22:05:00+00:00" }), NOW), "Yesterday 22:05")
})

test("row label: delivered in summer shows UK time", () => {
  const now = new Date(2026, 6, 2, 9, 0).getTime()
  assert.strictEqual(M.rowLabel(p("delivered", { deliveredAt: "2026-07-01T13:31:00+00:00" }), now), "Yesterday 14:31")
})

test("row label: no date", () => {
  assert.strictEqual(M.rowLabel(p("dispatched"), NOW), "")
})

test("row label: late (date already gone)", () => {
  assert.strictEqual(M.rowLabel(p("dispatched", { date: "2026-12-07" }), NOW), "Mon 7 Dec")
})

if (failures) { console.log(failures + " failed"); process.exit(1) }
console.log("all passed")
