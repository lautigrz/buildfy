const fs = require("node:fs");
const path = require("node:path");
const { _electron: electron } = require("playwright-core");

const root = path.resolve(__dirname, "..");
const artifacts = path.join(root, "artifacts");
fs.mkdirSync(artifacts, { recursive: true });

(async () => {
  const electronApp = await electron.launch({
    args: ["."],
    cwd: root,
    env: { ...process.env },
  });

  const page = await electronApp.firstWindow();
  await page.waitForLoadState("domcontentloaded");
  await page.waitForTimeout(2500);
  await page.screenshot({
    path: path.join(artifacts, "desktop-idle.png"),
    fullPage: true,
  });

  await page.getByRole("button", { name: /cargar ejemplo/i }).click();
  await page.waitForTimeout(400);
  await page.getByRole("button", { name: /generar cv/i }).click();

  await page.waitForSelector("canvas", { timeout: 180000 });
  await page.waitForTimeout(1500);
  await page.screenshot({
    path: path.join(artifacts, "desktop-result.png"),
    fullPage: true,
  });

  await electronApp.evaluate(({ BrowserWindow }) => {
    const win = BrowserWindow.getAllWindows()[0];
    win.setSize(390, 844);
  });
  await page.waitForTimeout(1200);
  await page.screenshot({
    path: path.join(artifacts, "mobile-result.png"),
    fullPage: true,
  });

  await electronApp.close();
  console.log("Screenshots written to", artifacts);
})().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
