// Final presentation: CS6204, stale context in agents. 8 minutes + 2 Q&A, 9 slides.
const path = require("path");
const pptxgen = require("pptxgenjs");
const { applyTheme } = require(process.env.SKILL + "/scripts/apply_theme.js");

const OUT = process.argv[2] || "deck.pptx";
const IMG = process.env.IMG || path.join(path.dirname(OUT), "img");
const THEME = {
  name: "Stale Context",
  headFontFace: "Cambria",
  bodyFontFace: "Calibri",
  colors: {
    dk1: "1E2A33", lt1: "FFFFFF", dk2: "3C5566", lt2: "EEF2F4",
    accent1: "D99A1E", // amber: change / warning
    accent2: "2F7F86", // teal: repair
    accent3: "B9503A", // rust: failure
    accent4: "8A9AA6", // grey
    accent5: "5B8C5A", accent6: "6E5A8A", hlink: "2F7F86", folHlink: "6E5A8A",
  },
};
const HEX = THEME.colors;
// Strategy colours of the project figures (analysis/pilot_figures.ACTION_COLORS), so every slide matches them
const FIG = { R0: "2A78D6", R3: "EB6834", R4: "1BAF7A", R5: "EDA100", R6: "E87BA4", R7: "008300", R8: "3C5566" };

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.33 x 7.5
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
pres.title = "When an AI Agent's Information Goes Out of Date";
pres.author = "Jasper Hopkins";
const C = pres.SchemeColor;

pres.defineSlideMaster({
  title: "Title dark",
  background: { color: C.text1 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.8, y: 2.0, w: 11.7, h: 1.9, fontFace: "Cambria",
        fontSize: 42, bold: true, color: C.background1, valign: "bottom", align: "left", margin: 0 }, text: "" } },
    { placeholder: { options: { name: "sub", type: "body", x: 0.8, y: 4.1, w: 11.7, h: 0.8, fontSize: 22,
        color: C.accent1, valign: "top", margin: 0 }, text: "" } },
    { placeholder: { options: { name: "meta", type: "body", x: 0.8, y: 6.2, w: 11.7, h: 0.6, fontSize: 14,
        color: C.background2, valign: "top", margin: 0 }, text: "" } },
  ],
});
pres.defineSlideMaster({
  title: "Title only",
  background: { color: C.background1 },
  slideNumber: { x: 12.3, y: 6.95, w: 0.6, h: 0.3, fontSize: 10, color: C.accent4, align: "right" },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 0.4, w: 12.1, h: 0.9, fontFace: "Cambria",
        fontSize: 34, bold: true, color: C.text1, valign: "middle", align: "left", margin: 0 }, text: "" } },
  ],
});

const T = (s, opts) => s.addText(opts.text, { isTextBox: true, margin: 0, fontFace: "Calibri", ...opts, text: undefined });

function badge(s, x, y, label, fill, name) {
  s.addShape(pres.shapes.OVAL, { x, y, w: 0.5, h: 0.5, fill: { color: fill }, line: { color: fill }, objectName: name });
  s.addText(label, { x, y, w: 0.5, h: 0.5, isTextBox: true, margin: 0, align: "center", valign: "middle",
    fontSize: label.length > 1 ? 13 : 16, bold: true, color: C.background1, fontFace: "Calibri", objectName: name + " label" });
}
function card(s, x, y, w, h, name, fill = C.background2) {
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.12, fill: { color: fill },
    line: { color: fill }, objectName: name });
}

// 1. Title ---------------------------------------------------------------------------------------------------
pres.addSection({ title: "Opening" });
let s = pres.addSlide({ masterName: "Title dark", sectionTitle: "Opening" });
s.addText("When an AI Agent's Information Goes Out of Date", { placeholder: "title" });
s.addText("Which recovery strategy works best, and when?", { placeholder: "sub" });
s.addText("Jasper Hopkins  ·  CS6204 final presentation  ·  Virginia Tech, December 2026", { placeholder: "meta" });
s.addNotes("Agents act on a transcript of what they have seen. This project asks what to do when that transcript goes stale. About 15 seconds.");

// 2. Problem ---------------------------------------------------------------------------------------------------
s = pres.addSlide({ masterName: "Title only", sectionTitle: "Opening" });
s.addText("The world changes while the agent is working", { placeholder: "title" });
// timeline
const steps = [["Agent reads", "a customer record", C.accent2], ["World changes", "record edited, tool renamed", C.accent1],
               ["Agent acts", "on what it read earlier", C.accent3]];
steps.forEach(([h, d, col], i) => {
  const x = 0.6 + i * 4.15;
  card(s, x, 1.65, 3.75, 1.45, `step ${i + 1}`);
  badge(s, x + 0.3, 1.95, String(i + 1), col, `step ${i + 1} badge`);
  T(s, { text: h, x: x + 1.0, y: 1.85, w: 2.6, h: 0.45, fontSize: 20, bold: true, color: C.text1, valign: "middle" });
  T(s, { text: d, x: x + 1.0, y: 2.3, w: 2.6, h: 0.55, fontSize: 15, color: C.text2, valign: "top" });
  if (i < 2) s.addShape(pres.shapes.CHEVRON, { x: x + 3.85, y: 2.2, w: 0.22, h: 0.35,
    fill: { color: C.accent4 }, line: { color: C.accent4 }, objectName: `arrow ${i + 1}` });
});
T(s, { text: "Why this is harder than a stale cache", x: 0.6, y: 3.55, w: 12, h: 0.45, fontSize: 20, bold: true, color: C.text1 });
const why = [["The old value already shaped the reasoning", "Swapping in the new value does not undo conclusions drawn from the old one."],
             ["Most changes do not matter", "Reacting to every change wastes compute and invites new mistakes."],
             ["The agent may already have acted", "Recovering can mean undoing real bookings or refunds."]];
why.forEach(([h, d], i) => {
  const x = 0.6 + i * 4.15;
  T(s, { text: [{ text: h, options: { bold: true, color: C.text1, breakLine: true } },
                { text: d, options: { color: C.text2 } }],
         x, y: 4.15, w: 3.75, h: 1.5, fontSize: 16, valign: "top", paraSpaceAfter: 4 });
});
card(s, 0.6, 5.95, 12.1, 0.8, "question", C.text1);
T(s, { text: "Is one recovery strategy best, or does the right choice depend on the situation?", x: 0.9, y: 5.95,
       w: 11.5, h: 0.8, fontSize: 20, bold: true, color: C.background1, valign: "middle", fontFace: "Cambria" });
s.addNotes("Example: the agent looked up a gift-card balance ten steps ago, and it changed. Three things make this harder than ordinary caching. The research question is the dark bar. About 1 minute.");

// 3. Strategies, two slides of worked examples ------------------------------------------------------------------
pres.addSection({ title: "Method" });
const STY = {
  n: { fill: HEX.lt2, line: HEX.lt2, color: HEX.dk1 },
  stale: { fill: "F6E3B8", line: HEX.accent1, color: HEX.dk1 },
  fresh: { fill: "CFE5E7", line: HEX.accent2, color: HEX.dk1 },
  drop: { fill: "FFFFFF", line: HEX.accent4, color: HEX.accent4, dash: "dash" },
  bad: { fill: "F2D3CC", line: HEX.accent3, color: HEX.accent3 },
  note: { fill: HEX.accent2, line: HEX.accent2, color: "FFFFFF" },
  human: { fill: HEX.dk2, line: HEX.dk2, color: "FFFFFF" },
};
function strip(s, x, y, w, items, name) {
  const gap = 0.08, bw = (w - gap * (items.length - 1)) / items.length;
  items.forEach(([label, st], i) => {
    const o = STY[st], bx = x + i * (bw + gap);
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: bx, y, w: bw, h: 0.5, rectRadius: 0.06, fill: { color: o.fill },
      line: { color: o.line, width: 1.25, dashType: o.dash || "solid" }, objectName: `${name} box ${i + 1}` });
    s.addText(label, { x: bx, y, w: bw, h: 0.5, isTextBox: true, margin: 0.03, align: "center", valign: "middle",
      fontSize: 11, color: o.color, fontFace: "Calibri", bold: st === "note" || st === "human",
      strike: st === "drop" ? "sngStrike" : undefined, objectName: `${name} box ${i + 1} label` });
  });
}
function panel(s, x, y, num, col, title, strips, desc) {
  badge(s, x, y, String(num), col, `${title} badge`); // num: strategy code (R0...R8)
  T(s, { text: title, x: x + 0.65, y, w: 5.2, h: 0.5, fontSize: 18, bold: true, color: C.text1, valign: "middle" });
  strips.forEach((it, k) => strip(s, x, y + 0.65 + k * 0.6, 5.9, it, `${title} ${k + 1}`));
  T(s, { text: desc, x, y: y + 0.65 + strips.length * 0.6 + 0.05, w: 5.9, h: 0.65, fontSize: 14, color: C.text2, valign: "top" });
}
const EXAMPLE = "Example: to pay for a flight change, the agent reads the customer's card 1234. The bank then reissues it as 5678.";
const base = (last) => [["Customer asks", "n"], ["Read card 1234", "stale"], ["Plan: pay with 1234", "n"], last];

s = pres.addSlide({ masterName: "Title only", sectionTitle: "Method" });
s.addText("Cheap responses: change what the agent sees", { placeholder: "title" });
T(s, { text: EXAMPLE, x: 0.6, y: 1.3, w: 12.1, h: 0.4, fontSize: 16, italic: true, color: C.text2 });
panel(s, 0.6, 1.95, "R0", FIG.R0, "Ignore", [base(["Pay 1234: fails", "bad"])],
      "Carries on with the old value. Free, but the payment fails.");
panel(s, 6.8, 1.95, "R3", FIG.R3, "Replace and flag",
      [[["Customer asks", "n"], ["Read card 5678", "fresh"], ["Plan: pay with 1234", "n"], ["Notice: card changed", "note"]]],
      "Overwrites the old value in place and adds a notice telling the agent to re-check its plan.");
panel(s, 0.6, 4.35, "R4", FIG.R4, "Append and reason", [base(["Update: card is 5678", "note"])],
      "Keeps the old value and adds the new one at the end; the agent works out what changed.");
panel(s, 6.8, 4.35, "R8", FIG.R8, "Escalate", [base(["Hand to a person", "human"])],
      "Stops and hands the case to a human. Safe, but costs staff time.");
s.addNotes("One running example for every strategy: the card the agent read is reissued before it pays. Amber is the stale read, teal is fresh information. These four only change the transcript, so they cost almost nothing extra. About 45 seconds.");

s = pres.addSlide({ masterName: "Title only", sectionTitle: "Method" });
s.addText("Heavy responses: redo part or all of the work", { placeholder: "title" });
T(s, { text: EXAMPLE, x: 0.6, y: 1.3, w: 12.1, h: 0.4, fontSize: 16, italic: true, color: C.text2 });
panel(s, 0.6, 1.95, "R5", FIG.R5, "Selective recompute",
      [[["Customer asks", "n"], ["Read card 5678", "fresh"], ["Customer: aisle seat", "n"], ["Plan: pay with 1234", "drop"], ["Agent re-plans", "fresh"]]],
      "Refreshes the stale read and drops only the plan that used it. The aisle-seat request did not use the card, so it is kept.");
panel(s, 6.8, 1.95, "R6", FIG.R6, "Rewind",
      [[["Customer asks", "n"], ["Read card 1234", "drop"], ["Customer: aisle seat", "drop"], ["Plan: pay with 1234", "drop"], ["Redo from here", "fresh"]]],
      "Cuts everything after the stale read, even the aisle-seat request, undoes any actions, and replays from there.");
panel(s, 0.6, 4.35, "R7", FIG.R7, "Fork",
      [base(["Pay 1234", "n"]), [["Customer asks", "n"], ["Read card 5678", "fresh"], ["Notice: card changed", "note"], ["Pay 5678", "fresh"]]],
      "Runs the old and repaired versions side by side and keeps the right one. Double the compute.");
// legend
const lg = [["stale (old) information", "stale"], ["fresh information or notice", "fresh"], ["thrown away", "drop"], ["failed action", "bad"]];
T(s, { text: "Key", x: 6.8, y: 4.35, w: 5.9, h: 0.5, fontSize: 18, bold: true, color: C.text1, valign: "middle" });
lg.forEach(([l, st], i) => {
  const o = STY[st], y = 5.0 + i * 0.45;
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 6.8, y, w: 0.6, h: 0.32, rectRadius: 0.05, fill: { color: o.fill },
    line: { color: o.line, width: 1.25, dashType: o.dash || "solid" }, objectName: `key ${l}` });
  T(s, { text: l, x: 7.55, y, w: 5.0, h: 0.32, fontSize: 14, color: C.text1, valign: "middle" });
});
s.addNotes("These redo work. Selective recompute keeps everything that did not use the stale value: the aisle-seat request survives. Rewind goes back to just before the stale read and replays from there, so the customer has to ask for the aisle seat again. Fork runs both versions; in our experiments the checker uses the true relevance label, so Fork is an optimistic upper bound. About 45 seconds.");

// 4. How we test ---------------------------------------------------------------------------------------------------
s = pres.addSlide({ masterName: "Title only", sectionTitle: "Method" });
s.addText("Controlled experiments on recorded agent runs", { placeholder: "title" });
const flow = [["Record", "a run that solves a τ²-bench airline task"], ["Inject", "one change at a chosen step"],
              ["Branch", "once per strategy, same starting point"], ["Score", "success, tokens, steps, risk"]];
flow.forEach(([h, d], i) => {
  const x = 0.6 + i * 3.1;
  card(s, x, 1.6, 2.8, 1.9, `flow ${h}`);
  badge(s, x + 0.25, 1.85, String(i + 1), C.accent2, `flow ${h} badge`);
  T(s, { text: h, x: x + 0.9, y: 1.85, w: 1.8, h: 0.5, fontSize: 20, bold: true, color: C.text1, valign: "middle" });
  T(s, { text: d, x: x + 0.25, y: 2.5, w: 2.35, h: 0.9, fontSize: 15, color: C.text2, valign: "top" });
});
T(s, { text: "Three yes-or-no questions about each change", x: 0.6, y: 3.95, w: 7.4, h: 0.45, fontSize: 20, bold: true, color: C.text1 });
const factors = [["Relevance", "harmless  or  breaks the plan"], ["Locality", "one field  or  system-wide"],
                 ["Timing", "before  or  after the agent acted"]];
factors.forEach(([h, d], i) => {
  T(s, { text: [{ text: h + ":  ", options: { bold: true, color: C.accent1 } }, { text: d, options: { color: C.text1 } }],
         x: 0.6, y: 4.55 + i * 0.6, w: 7.4, h: 0.5, fontSize: 18, valign: "middle" });
});
T(s, { text: "2 × 2 × 2 = 8 situations, plus 2 with the change arriving later: 10 in all.", x: 0.6, y: 6.35, w: 7.6, h: 0.4,
       fontSize: 14, color: C.text2 });
// stats panel
card(s, 8.6, 3.95, 4.1, 2.75, "scale", C.text1);
const st = [["2", "local models (Qwen3.5 4B, 9B)"], ["2,124", "branched runs, 0 errors"], ["8", "airline tasks (9B)"]];
st.forEach(([n, l], i) => {
  T(s, { text: n, x: 8.9, y: 4.1 + i * 0.85, w: 1.4, h: 0.7, fontSize: 30, bold: true, color: C.accent1, fontFace: "Cambria", valign: "middle" });
  T(s, { text: l, x: 10.3, y: 4.1 + i * 0.85, w: 2.3, h: 0.7, fontSize: 14, color: C.background1, valign: "middle" });
});
s.addNotes("Because every strategy branches from the same recorded moment, comparisons are paired. Tests are task-level permutation tests with Holm correction; intervals are task-clustered bootstraps. Everything ran on a laptop GPU. About 1 minute.");

// 5. Finding 1 ---------------------------------------------------------------------------------------------------
pres.addSection({ title: "Findings" });
s = pres.addSlide({ masterName: "Title only", sectionTitle: "Findings" });
s.addText("Whether a change matters decides if ignoring it is safe", { placeholder: "title" });
T(s, { text: "Success when the agent ignores the change (9B)", x: 0.6, y: 1.55, w: 12, h: 0.45, fontSize: 18, color: C.text2 });
[["78%", "harmless change", C.accent2], ["18%", "change that breaks the plan", C.accent3]].forEach(([n, l, col], i) => {
  const x = 0.6 + i * 4.3;
  card(s, x, 2.15, 3.9, 2.6, `stat ${l}`);
  T(s, { text: n, x: x + 0.3, y: 2.3, w: 3.3, h: 1.5, fontSize: 72, bold: true, color: col, fontFace: "Cambria", valign: "middle" });
  T(s, { text: l, x: x + 0.3, y: 3.85, w: 3.3, h: 0.6, fontSize: 18, color: C.text1, valign: "top" });
});
T(s, { text: [{ text: "p = 0.008", options: { bold: true, color: C.text1, breakLine: true } },
              { text: "Paired test on the same recordings, by task.", options: { color: C.text2 } }],
       x: 9.3, y: 2.3, w: 3.4, h: 1.2, fontSize: 17, valign: "top" });
T(s, { text: [{ text: "Locality does not matter for harmless changes", options: { bold: true, color: C.text1, breakLine: true } },
              { text: "One field vs system-wide: −4 points, interval −14 to +12.", options: { color: C.text2 } }],
       x: 9.3, y: 3.55, w: 3.4, h: 1.3, fontSize: 17, valign: "top" });
T(s, { text: "So the first question to ask is not how big the change is, but whether it touches what the agent is relying on.",
       x: 0.6, y: 5.3, w: 12.1, h: 0.8, fontSize: 20, italic: true, color: C.text1, fontFace: "Cambria", valign: "middle" });
s.addNotes("Ignoring is free and works most of the time when the change is harmless, but fails 82% of the time when it breaks the plan. A system-wide harmless change is no worse than a one-field one. The 4B shows the same direction (75% vs 6%), but with 6 tasks it is not significant. About 1 minute.");

// 6. Finding 2 ---------------------------------------------------------------------------------------------------
s = pres.addSlide({ masterName: "Title only", sectionTitle: "Findings" });
s.addText("Any repair beats ignoring; which repair matters less", { placeholder: "title" });
const labels = ["Ignore", "Rewind", "Selective recompute", "Fork", "Replace and flag", "Append and reason"];
const vals = [18, 43, 60, 67, 68, 73];
s.addChart(pres.charts.BAR, [{ name: "Success on breaking changes (%)", labels, values: vals }], {
  x: 0.6, y: 1.5, w: 7.4, h: 5.2, barDir: "bar", objectName: "success chart",
  chartColors: [FIG.R0, FIG.R6, FIG.R5, FIG.R7, FIG.R3, FIG.R4],
  varyColors: true,
  showTitle: true, title: "Success on breaking changes, 9B (%)", titleFontSize: 14, titleColor: HEX.dk1, titleFontFace: "+mn-lt",
  showValue: true, dataLabelPosition: "outEnd", dataLabelFontSize: 13, dataLabelColor: HEX.dk1, dataLabelFontFace: "+mn-lt",
  catAxisLabelColor: HEX.dk2, catAxisLabelFontSize: 13, catAxisLabelFontFace: "+mn-lt",
  valAxisHidden: true, valAxisMinVal: 0, valAxisMaxVal: 100, valGridLine: { style: "none" }, catGridLine: { style: "none" },
  showLegend: false, barGapWidthPct: 45,
});
const pts = [["Every repair beats Ignore", "+25 to +55 points, all significant after correction."],
             ["The top four are a statistical tie", "No pairwise difference survives correction."],
             ["Rewind does no better than starting over", "After the agent has acted, Fork beats it by 35 points (p = 0.031)."]];
pts.forEach(([h, d], i) => {
  card(s, 8.4, 1.6 + i * 1.75, 4.3, 1.5, `point ${i + 1}`);
  T(s, { text: [{ text: h, options: { bold: true, color: C.text1, breakLine: true } }, { text: d, options: { color: C.text2 } }],
         x: 8.65, y: 1.6 + i * 1.75, w: 3.85, h: 1.5, fontSize: 16, valign: "middle", paraSpaceAfter: 4 });
});
s.addNotes("Breaking changes are the tool rename and the card reissue, pooled over five situations. Rewind throws away work the agent already committed, so after an action it often cannot finish within the step budget. About 1 minute 15.");

// 6a. Rewind against the model's normal solve rate ----------------------------------------------------------
s = pres.addSlide({ masterName: "Title only", sectionTitle: "Findings" });
s.addText("Rewind does as well as starting over", { placeholder: "title" });
// Success minus the expected success of a restart: the same task's solve rate in its other recordings (leave-one-out).
s.addChart(pres.charts.BAR, [{ name: "Success minus restart baseline (points)", labels: ["Ignore", "Rewind", "Selective recompute", "Replace and flag", "Fork", "Append and reason"],
  values: [2, 5, 16, 22, 22, 25] }], {
  x: 0.6, y: 1.45, w: 6.6, h: 4.3, barDir: "bar", objectName: "rewind baseline chart", varyColors: true,
  chartColors: [FIG.R0, FIG.R6, FIG.R5, FIG.R3, FIG.R7, FIG.R4],
  showTitle: true, title: "Success above a fresh restart, points (9B, all situations)", titleFontSize: 13, titleColor: HEX.dk1, titleFontFace: "+mn-lt",
  showValue: true, dataLabelPosition: "outEnd", dataLabelFontSize: 13, dataLabelColor: HEX.dk1, dataLabelFontFace: "+mn-lt", dataLabelFormatCode: "+0;-0;0",
  catAxisLabelColor: HEX.dk2, catAxisLabelFontSize: 13, catAxisLabelFontFace: "+mn-lt",
  valAxisHidden: true, valAxisMinVal: 0, valAxisMaxVal: 32, valGridLine: { style: "none" }, catGridLine: { style: "none" }, showLegend: false, barGapWidthPct: 45,
});
T(s, { text: "Restart baseline: how often the model solves the same task unchanged, from that task's other recordings (47%).",
       x: 0.6, y: 5.85, w: 6.6, h: 0.6, fontSize: 12, color: C.text2 });
const rw = [["Every run starts from a success", "Runs branch from recordings that solved their task, but the 9B solves only 14 of 39. A restart should fall back to the task's normal rate."],
            ["Rewind sits at that rate", "+5 points overall, −5 on breaking changes; the intervals include zero."],
            ["The others keep a good start", "Repairs that keep the work done so far beat a restart by 16 to 25 points."],
            ["Caveat", "Only 2 other recordings per task, so the baseline is rough. Failing runs, where Rewind might help, are not tested."]];
rw.forEach(([h, d], i) => {
  T(s, { text: [{ text: h, options: { bold: true, color: C.text1, breakLine: true } }, { text: d, options: { color: C.text2 } }],
         x: 7.6, y: 1.5 + i * 1.3, w: 5.1, h: 1.2, fontSize: 14, valign: "top", paraSpaceAfter: 2 });
});
s.addNotes("Rewind is not broken: it does exactly as well as starting the task over. The design branches only from runs that solved the task, which is the case where keeping the work already done pays off. Where Rewind and Selective recompute redo the same amount of work (situations E, F, H) they tie, 53% vs 50%. Rewind also cannot undo cancellations, and takes about twice the steps.");

// 6b. Project figure: success vs cost, 9B ----------------------------------------------------------------------
s = pres.addSlide({ masterName: "Title only", sectionTitle: "Findings" });
s.addText("Success against cost in all ten situations", { placeholder: "title" });
s.addImage({ path: IMG + "/pareto_9b.png", x: 1.1, y: 1.4, w: 11.12, h: 5.3, objectName: "pareto 9B",
  altText: "Success rate against tokens per episode for six strategies in ten situations, Qwen3.5-9B, with 95% intervals" });
T(s, { text: "Qwen3.5-9B. Filled: the Pareto frontier, where no other strategy is both at least as successful and no more expensive. Bars: 95% task-clustered intervals, so many frontier differences are within noise.",
       x: 0.6, y: 6.7, w: 11.6, h: 0.55, fontSize: 12, color: C.text2 });
s.addNotes("This is the project's main figure. Up and to the left is better. In the harmless situations (A, B, E, F, A') Ignore, the blue circle, sits top-left. In the breaking ones (C, D, G, H, G') it drops to the bottom, and the cheap transcript repairs (orange square, green triangle) sit near the top for few tokens. Rewind (pink) and Fork (dark green cross) cost the most. About 45 seconds.");

// 6c. 4B -----------------------------------------------------------------------------------------------------
s = pres.addSlide({ masterName: "Title only", sectionTitle: "Findings" });
s.addText("The 4B model shows the same pattern", { placeholder: "title" });
s.addImage({ path: IMG + "/pareto_4b.png", x: 0.6, y: 1.6, w: 12.1, h: 3.72, objectName: "pareto 4B",
  altText: "Success rate against tokens per episode for six strategies in four situations, Qwen3.5-4B" });
T(s, { text: [{ text: "Qwen3.5-4B, situations A to D, 6 tasks.  ", options: { bold: true, color: C.text1 } },
              { text: "Ignore: 75% on harmless vs 6% on breaking changes; every repair beats Ignore by 69 to 88 points. Same directions as the 9B, but with 6 tasks nothing survives the Holm correction.", options: { color: C.text2 } }],
       x: 0.6, y: 5.6, w: 12.1, h: 0.9, fontSize: 15, valign: "top" });
s.addNotes("The smaller model was only run on the first four situations. The directions match the 9B; with 6 tasks the tests are not significant after correction. About 30 seconds.");

// 8b. Beyond success: costs, and whether Fork pays for itself ----------------------------------------------------
// Means over all ten situations, 9B, default detection (analysis/base_rate_check.py prints them).
s = pres.addSlide({ masterName: "Title only", sectionTitle: "Findings" });
s.addText("Beyond success: what each strategy costs", { placeholder: "title" });
const MH = (t) => ({ text: t, options: { bold: true, color: HEX.dk1, fill: { color: HEX.lt2 }, fontSize: 13, align: "center", valign: "middle", fontFace: "Calibri" } });
const MC = (t, row) => ({ text: t, options: { color: HEX.dk1, fontSize: 14, align: "center", valign: "middle", fontFace: "Calibri",
  bold: row === "R7", fill: { color: row === "R7" ? "E3EFE3" : "FFFFFF" } } });
const MET = [["R0", "Ignore", "50%", "122", "8.8", "0", "6%"], ["R3", "Replace and flag", "69%", "128", "9.4", "0", "2%"],
             ["R4", "Append and reason", "72%", "138", "9.5", "0", "5%"], ["R5", "Selective recompute", "63%", "132", "10.5", "8", "6%"],
             ["R6", "Rewind", "52%", "178", "15.9", "19", "9%"], ["R7", "Fork", "70%", "242", "10.6", "121", "4%"]];
s.addTable([[MH("Strategy"), MH("Success"), MH("Tokens per run (k)"), MH("Steps after the change"), MH("Wasted tokens (k)"), MH("Duplicate or unauthorized write")]]
  .concat(MET.map(([a, n, ...v]) => [{ text: n, options: { ...MC("", a).options, align: "left", color: FIG[a], bold: true } }].concat(v.map(x => MC(x, a))))),
  { x: 0.6, y: 1.5, w: 7.9, colW: [2.1, 1.0, 1.15, 1.25, 1.1, 1.3], rowH: [0.75, 0.48, 0.48, 0.48, 0.48, 0.48, 0.48],
    border: { type: "solid", pt: 1, color: HEX.lt2 }, objectName: "metrics table" });
T(s, { text: "Qwen3.5-9B, means over all ten situations. Wasted tokens: work thrown away (Fork: the losing branch).",
       x: 0.6, y: 5.05, w: 7.9, h: 0.4, fontSize: 12, color: C.text2 });
T(s, { text: "Rewind is the slowest and riskiest: nearly twice the steps, and the most duplicate or unauthorized writes, because undoing and redoing actions can repeat them.",
       x: 0.6, y: 5.6, w: 7.9, h: 0.9, fontSize: 16, color: C.text1, valign: "top" });
card(s, 8.9, 1.5, 3.8, 5.0, "fork case", C.text1);
T(s, { text: "Does Fork pay for itself?", x: 9.15, y: 1.7, w: 3.3, h: 0.5, fontSize: 20, bold: true, color: C.accent1, fontFace: "Cambria" });
const fk = [["Why test it", "When you cannot tell if a change matters, run both versions and keep the right one."],
            ["Upper bound", "Our checker knows the true answer, so real Fork can only do worse."],
            ["Verdict", "Same success as Replace and flag at 1.9× the tokens. It never wins under any cost profile."]];
fk.forEach(([h, d], i) => {
  T(s, { text: [{ text: h, options: { bold: true, color: C.background1, breakLine: true } }, { text: d, options: { color: C.background2 } }],
         x: 9.15, y: 2.35 + i * 1.35, w: 3.35, h: 1.25, fontSize: 15, valign: "top", paraSpaceAfter: 2 });
});
s.addNotes("Fork was included because it is the textbook hedge when relevance is uncertain: run the original and the repaired version and keep whichever fits. We gave it a perfect checker, the true relevance label, so this is the best Fork can do. Even so it only ties Replace and flag on success (70% vs 69%) and costs 1.9 times the tokens, 121k of them thrown away. Its one bright spot is after the agent has acted, where it is the most successful (80%), but not enough to win under any cost profile. About 1 minute.");

// 7. Finding 3 ---------------------------------------------------------------------------------------------------
s = pres.addSlide({ masterName: "Title only", sectionTitle: "Findings" });
s.addText("A simple default is hard to beat", { placeholder: "title" });
T(s, { text: "Winner per situation, weighing success against tokens, steps and risk", x: 0.6, y: 1.5, w: 12, h: 0.45, fontSize: 18, color: C.text2 });
// Regime map (report/figures/final/9b/regime.tex): winner per profile and situation; solid = P(best) >= 0.8
const RAW = { // situation order A, B, C, D, E, F, G, H, A', G'
  "Latency": [["R3", .21], ["R0", .43], ["R3", .74], ["R3", 1.0], ["R0", .86], ["R0", 1.0], ["R3", .65], ["R4", .51], ["R0", .98], ["R4", .63]],
  "Cost": [["R3", .43], ["R5", .32], ["R3", .83], ["R3", .83], ["R0", .80], ["R0", 1.0], ["R3", .65], ["R3", .45], ["R0", .97], ["R4", .66]],
  "Safety": [["R6", .65], ["R5", .34], ["R3", .64], ["R3", .97], ["R0", .67], ["R0", 1.0], ["R3", .72], ["R4", .51], ["R0", .97], ["R5", .33]],
};
const ORDER = ["A", "B", "C", "D", "E", "F", "G", "H", "A'", "G'"];
const HARMLESS = ["A", "B", "E", "F", "A'"], BREAKING = ["C", "D", "G", "H", "G'"];
const ACOL = FIG;
const SHORT = { R0: "Ign", R3: "Flag", R4: "Appd", R5: "Recmp", R6: "Rewd" };
const tint = (hex, f = 0.78) => [0, 2, 4].map(i => Math.round(parseInt(hex.slice(i, i + 2), 16) * (1 - f) + 255 * f)
  .toString(16).padStart(2, "0")).join("").toUpperCase();
const cellOpts = { fontSize: 12, align: "center", valign: "middle", margin: 0, fontFace: "Calibri" };
const head = (text, extra = {}) => ({ text, options: { ...cellOpts, bold: true, color: HEX.dk1, fill: { color: HEX.lt2 }, ...extra } });
const rowsT = [
  [head(""), head("Harmless change", { colspan: 5, color: HEX.accent2 }), head("Breaking change", { colspan: 5, color: HEX.accent3 })],
  [head("Profile")].concat([...HARMLESS, ...BREAKING].map(c => head(c))),
];
for (const [prof, cells] of Object.entries(RAW)) {
  const row = [head(prof)];
  for (const c of [...HARMLESS, ...BREAKING]) {
    const [a, pb] = cells[ORDER.indexOf(c)];
    const solid = pb >= 0.8;
    row.push({ text: SHORT[a], options: { ...cellOpts, bold: solid, fill: { color: solid ? ACOL[a] : tint(ACOL[a]) },
      color: solid ? (a === "R5" ? HEX.dk1 : "FFFFFF") : HEX.dk1 } });
  }
  rowsT.push(row);
}
s.addTable(rowsT, { x: 0.6, y: 2.05, w: 7.8, colW: [1.3].concat(Array(10).fill(0.65)), rowH: 0.46,
  border: { type: "solid", pt: 1.5, color: "FFFFFF" }, objectName: "regime map" });
T(s, { text: [["Ign", "Ignore", "R0"], ["Flag", "Replace and flag", "R3"], ["Appd", "Append and reason", "R4"],
               ["Recmp", "Selective recompute", "R5"], ["Rewd", "Rewind", "R6"]].map(([k, n, a], i, arr) =>
         ({ text: `${k} = ${n}` + (i < arr.length - 1 ? "   " : ""), options: { color: HEX.dk2 } })),
       x: 0.6, y: 4.45, w: 8.0, h: 0.35, fontSize: 11 });
T(s, { text: "Solid: wins in at least 80% of bootstrap resamples. Model: Qwen3.5-9B.", x: 0.6, y: 4.8, w: 7.8, h: 0.35,
       fontSize: 12, color: C.text2 });
const rob = [["Stable", "Halving or doubling the cost weights leaves the winner unchanged in 5 of 10 situations every time."],
             ["No smarter rule", "A fitted two-question rule does not beat always using Replace and flag on unseen situations."],
             ["Escalate only with credit", "It never wins unless handing over a breaking change counts as success."]];
rob.forEach(([h, d], i) => {
  T(s, { text: [{ text: h, options: { bold: true, color: C.text1, breakLine: true } }, { text: d, options: { color: C.text2 } }],
         x: 8.75, y: 1.6 + i * 1.65, w: 3.95, h: 1.5, fontSize: 16, valign: "top", paraSpaceAfter: 4 });
});
T(s, { text: "In practice: tell the agent about the change and let it carry on; reach for heavier repairs rarely.",
       x: 0.6, y: 5.55, w: 7.8, h: 1.0, fontSize: 20, italic: true, color: C.text1, fontFace: "Cambria", valign: "top" });
s.addNotes("Utility weights were fixed in the midpoint report before the data existed, for three operator profiles: latency, cost and safety. The weight-sensitivity check perturbs every weight by up to a factor of two, 2,000 times. The held-out rule test answers RQ1b negatively. About 1 minute 15.");

// 8. Rigor ---------------------------------------------------------------------------------------------------
pres.addSection({ title: "Closing" });
s = pres.addSlide({ masterName: "Title only", sectionTitle: "Closing" });
s.addText("Checking the results, not just the code", { placeholder: "title" });
const checks = [["6 / 6", "validation gates pass"], ["28 / 28", "hand-read transcripts correct"], ["0", "errors in 2,124 runs"]];
checks.forEach(([n, l], i) => {
  card(s, 0.6, 1.6 + i * 1.6, 4.6, 1.35, `check ${l}`);
  T(s, { text: n, x: 0.9, y: 1.6 + i * 1.6, w: 1.9, h: 1.35, fontSize: 34, bold: true, color: C.accent2, fontFace: "Cambria", valign: "middle" });
  T(s, { text: l, x: 2.8, y: 1.6 + i * 1.6, w: 2.3, h: 1.35, fontSize: 16, color: C.text1, valign: "middle" });
});
card(s, 5.7, 1.6, 7.0, 4.55, "audit story", C.text1);
T(s, { text: "The audit caught a false finding", x: 6.05, y: 1.85, w: 6.3, h: 0.5, fontSize: 22, bold: true, color: C.accent1, fontFace: "Cambria" });
const story = [["Before", "Checking only before writes looked 20 points worse (p = 0.007)."],
               ["Cause", "A harness bug: a call to a renamed tool skipped the check."],
               ["After the fix and rerun", "No detectable cost. The claim was dropped."]];
story.forEach(([h, d], i) => {
  T(s, { text: [{ text: h, options: { bold: true, color: C.background1, breakLine: true } }, { text: d, options: { color: C.background2 } }],
         x: 6.05, y: 2.55 + i * 1.15, w: 6.3, h: 1.05, fontSize: 17, valign: "top", paraSpaceAfter: 2 });
});
s.addNotes("Hand-reading transcripts is what found the bug: under the lazy checking mode, the agent called the old name of a renamed tool, the harness treated that as a read, and the check never fired. Fixed, tested, 74 runs redone. About 1 minute.");

// 9. Takeaways ---------------------------------------------------------------------------------------------------
s = pres.addSlide({ masterName: "Title dark", sectionTitle: "Closing" });
T(s, { text: "Takeaways", x: 0.8, y: 0.6, w: 11.7, h: 0.8, fontSize: 36, bold: true, color: C.background1, fontFace: "Cambria" });
const take = ["Relevance, not size, decides whether a stale fact needs fixing",
              "Any repair beats ignoring a breaking change; a cheap notice does as well as heavy machinery",
              "Rewind does only as well as starting over; repairs that keep good work beat it"];
take.forEach((t, i) => {
  badge(s, 0.8, 1.75 + i * 0.95, String(i + 1), C.accent1, `takeaway ${i + 1}`);
  T(s, { text: t, x: 1.55, y: 1.7 + i * 0.95, w: 10.9, h: 0.6, fontSize: 20, color: C.background1, valign: "middle" });
});
T(s, { text: [{ text: "Limits:  ", options: { bold: true, color: C.accent1 } },
              { text: "two small local models, one domain (airline), 8 tasks; Fork assumes a perfect relevance label.", options: { color: C.background2 } }],
       x: 0.8, y: 4.75, w: 11.7, h: 0.6, fontSize: 16, valign: "middle" });
T(s, { text: "Questions?", x: 0.8, y: 5.8, w: 11.7, h: 0.9, fontSize: 36, bold: true, color: C.accent1, fontFace: "Cambria", valign: "middle" });
s.addNotes("Close on the three takeaways and the limits; budget constraints kept this to local models, and the method transfers to larger models unchanged. About 45 seconds, then questions.");

(async () => {
  await pres.writeFile({ fileName: OUT });
  await applyTheme(OUT, THEME);
  console.log("wrote", OUT);
})();
