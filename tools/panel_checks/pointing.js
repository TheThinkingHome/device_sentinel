// File: tools/panel_checks/pointing.js, Version: 0.33.2 (2026-12-28)
// Points at a place on a chart and gives back the words in the box beside
// the pointer (rule DASH-24). jsdom lays nothing out, so a chart's own
// units are its pixels.
const tipAt = (chart, x, y, kind = "mousemove") => {
  const host = chart.closest(".charthost");
  const { MouseEvent } = chart.ownerDocument.defaultView;
  chart.dispatchEvent(new MouseEvent(kind, { bubbles: true, clientX: x, clientY: y }));
  const tip = host && host.querySelector(".linetip");
  return tip && !tip.hidden ? [...tip.querySelectorAll("p")].map((p) => p.textContent) : [];
};
// At an upright line's middle, or at a circle.
const tipOn = (node, y) => (node.tagName === "circle"
  ? tipAt(node.closest("svg"), Number(node.getAttribute("cx")), Number(node.getAttribute("cy")))
  : tipAt(node.closest("svg"), Number(node.getAttribute("x1")), y === undefined ? 100 : y));
module.exports = { tipAt, tipOn };
