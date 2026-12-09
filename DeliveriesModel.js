.pragma library

// Pure display logic for the deliveries panel: grouping parcels by stage and
// labelling each row's date. Qt-free so tests/model.test.js can run it under
// node.

var STAGES = [
  { stage: "out_for_delivery", label: "Out for delivery" },
  { stage: "dispatched", label: "Dispatched" },
  { stage: "ordered", label: "Ordered" },
  { stage: "delivered", label: "Delivered" }
]
var DAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]
var MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

function groups(parcels) {
  var list = parcels || []
  var out = []
  for (var i = 0; i < STAGES.length; i++) {
    var items = list.filter(function(p) { return p.stage === STAGES[i].stage })
    if (items.length > 0) out.push({ stage: STAGES[i].stage, label: STAGES[i].label, items: items })
  }
  return out
}

function countOnTheWay(parcels) {
  return (parcels || []).filter(function(p) { return p.stage !== "delivered" }).length
}

// "2026-12-10" as a local Date at noon (clear of any DST edge).
function parseDay(key) {
  var m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(key || ""))
  return m ? new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]), 12) : null
}

function sameDay(a, b) {
  return a.getFullYear() === b.getFullYear() && a.getMonth() === b.getMonth() && a.getDate() === b.getDate()
}

function pad(n) { return (n < 10 ? "0" : "") + n }

function dayLabel(day, now) {
  var today = new Date(now)
  var tomorrow = new Date(today.getFullYear(), today.getMonth(), today.getDate() + 1, 12)
  if (sameDay(day, today)) return "Today"
  if (sameDay(day, tomorrow)) return "Tomorrow"
  return DAYS[day.getDay()] + " " + day.getDate() + " " + MONTHS[day.getMonth()]
}

function rowLabel(parcel, nowMs) {
  if (!parcel) return ""
  if (parcel.stage === "delivered" && parcel.deliveredAt) {
    var at = new Date(parcel.deliveredAt)
    if (isNaN(at.getTime())) return ""
    var today = new Date(nowMs)
    var yesterday = new Date(today.getFullYear(), today.getMonth(), today.getDate() - 1, 12)
    var clock = pad(at.getHours()) + ":" + pad(at.getMinutes())
    if (sameDay(at, today)) return "Today " + clock
    if (sameDay(at, yesterday)) return "Yesterday " + clock
    return dayLabel(at, nowMs) + " " + clock
  }
  var day = parseDay(parcel.date)
  if (parcel.window) {
    if (!day || sameDay(day, new Date(nowMs))) return parcel.window
    return DAYS[day.getDay()] + " " + parcel.window
  }
  if (!day) return ""
  var end = parseDay(parcel.dateEnd)
  if (end) {
    if (day.getMonth() === end.getMonth())
      return day.getDate() + "–" + end.getDate() + " " + MONTHS[end.getMonth()]
    return day.getDate() + " " + MONTHS[day.getMonth()] + "–" + end.getDate() + " " + MONTHS[end.getMonth()]
  }
  return dayLabel(day, nowMs)
}

if (typeof module !== "undefined") {
  module.exports = { groups: groups, countOnTheWay: countOnTheWay, rowLabel: rowLabel, parseDay: parseDay }
}
