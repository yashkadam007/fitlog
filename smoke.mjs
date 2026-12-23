// Read-only production browser check. All writes are tested on a synthetic DB.
import { chromium } from "playwright-core";
import assert from "node:assert/strict";
const base = process.argv[2];
assert(base, "Supply Fitlog base URL");
const browser = await chromium.launch({
  executablePath:
    process.env.CHROME ||
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
  headless: true,
});
try {
  for (const width of [1280, 390]) {
    const p = await browser.newPage({ viewport: { width, height: 860 } });
    const errors = [];
    p.on("pageerror", (e) => errors.push(e.message));
    p.on("response", (r) => {
      if (!r.ok() && r.status() >= 400) errors.push([r.url(), r.status()]);
    });
    await p.goto(base);
    await p
      .getByText("Weekly plan", { exact: true })
      .waitFor({ timeout: 12000 });
    const click = (name) =>
      p
        .getByRole("button", { name, exact: true })
        .first()
        .click({ timeout: 4000 });
    for (const tab of ["Training", "History", "Recovery", "Import"]) {
      await click(tab);
      assert(
        await p.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
        `${tab} overflows at ${width}`,
      );
      if (tab === "History") {
        await click("Running");
        await p.getByLabel("Running year").waitFor();
        assert.equal(await p.locator(".running .bar").count(), 12);
        assert(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
        await click("Yearly");
        assert(await p.locator(".running .bar").count() > 0);
        await click("Gym");
        if (await p.locator("#exercise-history select").count()) {
          await p.locator("#exercise-history summary").click();
          await p
            .locator("#exercise-history select")
            .selectOption({ index: 0 });
          assert((await p.locator("#exercise-history tbody tr").count()) > 0);
        }
      }
    }
    await click("Training");
    await click("Previous week");
    await click("Today");
    await click("+ Log workout");
    await p.getByRole("dialog").waitFor();
    await click("Close");
    assert.deepEqual(errors, []);
    console.log("All views passed at", width);
    await p.close();
  }
} finally {
  await browser.close();
}
