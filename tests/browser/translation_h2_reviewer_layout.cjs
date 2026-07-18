"use strict";

const {chromium} = require("playwright");

const baseUrl = process.env.A1_H2_REVIEW_URL || "http://127.0.0.1:8765/";
const screenshots = {
  desktop: process.env.A1_H2_DESKTOP_SCREENSHOT || "/tmp/a1_h2_reviewer_desktop.png",
  mobile: process.env.A1_H2_MOBILE_SCREENSHOT || "/tmp/a1_h2_reviewer_mobile.png",
};

function assert(condition, message) {
  if (!condition) throw new Error(message);
}

async function inspectViewport(browser, name, viewport) {
  const context = await browser.newContext({viewport});
  const page = await context.newPage();
  await page.goto(baseUrl, {waitUntil: "networkidle"});
  await page.locator("#progress-text").waitFor({state: "visible"});
  await page.waitForFunction(() => document.querySelector("#record-position")?.textContent !== "0 / 0");

  const initial = await page.evaluate(() => ({
    progress: document.querySelector("#progress-text")?.textContent,
    position: document.querySelector("#record-position")?.textContent,
    sourceLength: document.querySelector("#source-text")?.textContent.length,
    candidateLength: document.querySelector("#candidate-text")?.textContent.length,
    occurrenceRows: document.querySelectorAll("#occurrence-rows tr").length,
    exportDisabled: document.querySelector("#export")?.disabled,
  }));
  assert(initial.progress === "0 / 4,854", `${name}: unexpected progress ${initial.progress}`);
  assert(initial.position === "1 / 4854", `${name}: unexpected position ${initial.position}`);
  assert(initial.sourceLength > 0, `${name}: source text did not render`);
  assert(initial.candidateLength > 0, `${name}: candidate text did not render`);
  assert(initial.occurrenceRows > 0, `${name}: occurrence trace did not render`);
  assert(initial.exportDisabled, `${name}: incomplete review packet must not be exportable`);

  await page.evaluate(() => window.scrollTo(0, document.documentElement.scrollHeight));
  await page.waitForTimeout(100);
  const layout = await page.evaluate(() => {
    const actionBar = document.querySelector(".action-bar").getBoundingClientRect();
    const occurrenceBand = document.querySelector(".occurrence-band").getBoundingClientRect();
    const actionButtons = [...document.querySelectorAll(".action-bar button")].map((button) => {
      const rect = button.getBoundingClientRect();
      return {
        id: button.id,
        left: rect.left,
        right: rect.right,
        top: rect.top,
        bottom: rect.bottom,
        width: rect.width,
        height: rect.height,
        textFits: button.scrollWidth <= button.clientWidth && button.scrollHeight <= button.clientHeight,
      };
    });
    const overlaps = [];
    for (let leftIndex = 0; leftIndex < actionButtons.length; leftIndex += 1) {
      for (let rightIndex = leftIndex + 1; rightIndex < actionButtons.length; rightIndex += 1) {
        const left = actionButtons[leftIndex];
        const right = actionButtons[rightIndex];
        if (left.left < right.right && left.right > right.left && left.top < right.bottom && left.bottom > right.top) {
          overlaps.push(`${left.id}:${right.id}`);
        }
      }
    }
    return {
      innerWidth: window.innerWidth,
      scrollWidth: document.documentElement.scrollWidth,
      actionBar: {top: actionBar.top, bottom: actionBar.bottom},
      occurrenceBottom: occurrenceBand.bottom,
      actionButtons,
      overlaps,
    };
  });

  assert(layout.scrollWidth <= layout.innerWidth, `${name}: horizontal overflow ${layout.scrollWidth} > ${layout.innerWidth}`);
  assert(layout.occurrenceBottom <= layout.actionBar.top + 1, `${name}: action bar covers the occurrence trace`);
  assert(layout.overlaps.length === 0, `${name}: overlapping action buttons ${layout.overlaps.join(", ")}`);
  for (const button of layout.actionButtons) {
    assert(button.width > 0 && button.height > 0, `${name}: hidden action ${button.id}`);
    assert(button.left >= 0 && button.right <= layout.innerWidth + 1, `${name}: clipped action ${button.id}`);
    assert(button.textFits, `${name}: action label overflows ${button.id}`);
  }

  await page.evaluate(() => window.scrollTo(0, 0));
  await page.waitForTimeout(100);
  await page.screenshot({path: screenshots[name], fullPage: false});
  await context.close();
  return {name, viewport, screenshot: screenshots[name], initial, layout};
}

(async () => {
  const browser = await chromium.launch({headless: true});
  try {
    const results = [];
    results.push(await inspectViewport(browser, "desktop", {width: 1440, height: 1000}));
    results.push(await inspectViewport(browser, "mobile", {width: 390, height: 844}));
    process.stdout.write(`${JSON.stringify({status: "PASS", results})}\n`);
  } finally {
    await browser.close();
  }
})().catch((error) => {
  process.stderr.write(`${error.stack || error.message}\n`);
  process.exitCode = 1;
});
