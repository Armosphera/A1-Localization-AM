"use strict";

const {chromium} = require("playwright");

const baseUrl = process.env.A1_ARMSOFT_MODE_URL || "http://127.0.0.1:8077";
const database = process.env.A1_ARMSOFT_MODE_DB || "a1_armsoft_mode_i18n";
const actionId = process.env.A1_ARMSOFT_MODE_ACTION_ID || "167";
const login = process.env.A1_ARMSOFT_MODE_LOGIN || "admin";
const password = process.env.A1_ARMSOFT_MODE_PASSWORD;
const screenshots = {
    desktop: process.env.A1_ARMSOFT_MODE_DESKTOP_SCREENSHOT || "/tmp/a1_armsoft_modes_desktop.png",
    mobile: process.env.A1_ARMSOFT_MODE_MOBILE_SCREENSHOT || "/tmp/a1_armsoft_modes_mobile.png",
};

function assert(condition, message) {
    if (!condition) throw new Error(message);
}

async function authenticate(page) {
    assert(password, "A1_ARMSOFT_MODE_PASSWORD is required");
    await page.goto(`${baseUrl}/web/login?db=${database}`, {waitUntil: "networkidle"});
    await page.locator('input[name="login"]').fill(login);
    await page.locator('input[name="password"]').fill(password);
    await Promise.all([
        page.waitForURL((url) => !url.pathname.startsWith("/web/login")),
        page.locator('button[type="submit"]').click(),
    ]);
}

async function inspectViewport(browser, name, viewport) {
    const context = await browser.newContext({viewport});
    const page = await context.newPage();
    await authenticate(page);
    await page.goto(`${baseUrl}/odoo/action-${actionId}`, {waitUntil: "domcontentloaded"});
    const workspace = page.locator(".o_a1_armsoft_trace");
    await workspace.waitFor({state: "visible"});
    const connectionTab = page.locator(".o_a1_armsoft_tabs button").first();
    await connectionTab.click();
    await page.locator(".o_a1_armsoft_mode_grid").waitFor({state: "visible"});

    const copy = await page.evaluate(() => ({
        tab: document.querySelector(".o_a1_armsoft_tabs button")?.textContent.trim(),
        heading: document.querySelector(".o_a1_armsoft_single_view h2")?.textContent.trim(),
        modes: [...document.querySelectorAll(".o_a1_armsoft_mode_card h3")].map((node) => node.textContent.trim()),
        warning: document.querySelector(".o_a1_armsoft_single_view .alert")?.textContent.trim(),
        enabledRequestButtons: [...document.querySelectorAll(".o_a1_armsoft_mode_card button")]
            .filter((button) => !button.disabled).length,
    }));
    assert(copy.tab === "Միացում", `${name}: connection tab is not Armenian: ${copy.tab}`);
    assert(copy.heading === "Armsoft-ի միացում", `${name}: connection heading is not Armenian: ${copy.heading}`);
    assert(copy.modes.length === 4, `${name}: expected four connection modes, got ${copy.modes.length}`);
    assert(
        JSON.stringify(copy.modes) === JSON.stringify([
            "Ֆայլի ներմուծում",
            "Տվյալների բազայի մասնավոր հայելային պատճեն",
            "Առցանց API",
            "Հիբրիդային վերահսկում",
        ]),
        `${name}: unexpected Armenian mode labels ${JSON.stringify(copy.modes)}`
    );
    assert(copy.warning, `${name}: unavailable-gateway warning did not render`);
    assert(copy.enabledRequestButtons === 0, `${name}: gateway-unavailable requests must remain disabled`);

    const layout = await page.evaluate(() => {
        const cards = [...document.querySelectorAll(".o_a1_armsoft_mode_card")].map((card) => {
            const rect = card.getBoundingClientRect();
            const button = card.querySelector("button");
            return {
                left: rect.left,
                right: rect.right,
                top: rect.top,
                bottom: rect.bottom,
                textFits: card.scrollWidth <= card.clientWidth,
                buttonFits: button.scrollWidth <= button.clientWidth && button.scrollHeight <= button.clientHeight,
            };
        });
        const tabs = [...document.querySelectorAll(".o_a1_armsoft_tabs button")].map((tab) => {
            const rect = tab.getBoundingClientRect();
            return {
                left: rect.left,
                right: rect.right,
                top: rect.top,
                bottom: rect.bottom,
                textFits: tab.scrollWidth <= tab.clientWidth && tab.scrollHeight <= tab.clientHeight,
            };
        });
        const overlaps = [];
        for (let leftIndex = 0; leftIndex < cards.length; leftIndex += 1) {
            for (let rightIndex = leftIndex + 1; rightIndex < cards.length; rightIndex += 1) {
                const left = cards[leftIndex];
                const right = cards[rightIndex];
                if (left.left < right.right && left.right > right.left && left.top < right.bottom && left.bottom > right.top) {
                    overlaps.push(`${leftIndex}:${rightIndex}`);
                }
            }
        }
        const tabOverlaps = [];
        for (let leftIndex = 0; leftIndex < tabs.length; leftIndex += 1) {
            for (let rightIndex = leftIndex + 1; rightIndex < tabs.length; rightIndex += 1) {
                const left = tabs[leftIndex];
                const right = tabs[rightIndex];
                if (left.left < right.right && left.right > right.left && left.top < right.bottom && left.bottom > right.top) {
                    tabOverlaps.push(`${leftIndex}:${rightIndex}`);
                }
            }
        }
        return {
            innerWidth: window.innerWidth,
            scrollWidth: document.documentElement.scrollWidth,
            cards,
            overlaps,
            tabs,
            tabOverlaps,
        };
    });
    assert(layout.scrollWidth <= layout.innerWidth, `${name}: horizontal overflow ${layout.scrollWidth} > ${layout.innerWidth}`);
    assert(layout.overlaps.length === 0, `${name}: overlapping cards ${layout.overlaps.join(", ")}`);
    assert(layout.tabOverlaps.length === 0, `${name}: overlapping tabs ${layout.tabOverlaps.join(", ")}`);
    for (const [index, tab] of layout.tabs.entries()) {
        assert(tab.textFits, `${name}: tab ${index} label overflows`);
    }
    for (const [index, card] of layout.cards.entries()) {
        assert(card.textFits, `${name}: card ${index} text overflows`);
        assert(card.buttonFits, `${name}: card ${index} button label overflows`);
        assert(card.left >= 0 && card.right <= layout.innerWidth + 1, `${name}: card ${index} is clipped`);
    }

    await page.screenshot({path: screenshots[name], fullPage: true});
    await context.close();
    return {name, viewport, screenshot: screenshots[name], copy, layout};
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
