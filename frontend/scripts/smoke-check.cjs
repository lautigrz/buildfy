const fs = require("node:fs");
const path = require("node:path");
const { _electron: electron } = require("playwright-core");

const root = path.resolve(__dirname, "..");
fs.mkdirSync(path.join(root, "artifacts"), { recursive: true });

(async () => {
  const electronApp = await electron.launch({
    args: ["."],
    cwd: root,
    env: { ...process.env },
  });
  const page = await electronApp.firstWindow();
  await page.waitForLoadState("domcontentloaded");
  await page.waitForTimeout(1200);

  const profileSelect = page.locator("#profile-select");
  await profileSelect.waitFor();
  await page.waitForFunction(
    () => {
      const select = document.querySelector("#profile-select");
      return (
        select instanceof HTMLSelectElement &&
        !select.disabled &&
        select.options.length > 0 &&
        select.value.length > 0
      );
    },
    null,
    { timeout: 15000 },
  );
  const profileValue = await profileSelect.inputValue();
  if (!profileValue) {
    throw new Error("No se cargó ningún perfil de origen.");
  }

  const importButton = page.getByRole("button", { name: /importar json/i });
  if (await importButton.isDisabled()) {
    throw new Error("El botón de importar perfil quedó deshabilitado.");
  }

  await page
    .getByRole("button", { name: /elegir proveedor y modelo/i })
    .click();
  const providerSelect = page.locator("#provider-select");
  if (await providerSelect.count()) {
    if ((await providerSelect.locator("option").count()) === 0) {
      throw new Error("No se detectaron proveedores disponibles.");
    }
  }
  await page.keyboard.press("Escape");

  const textarea = page.locator("#job-description");
  await page.getByRole("button", { name: /cargar ejemplo/i }).click();
  await textarea.waitFor();
  const value = await textarea.inputValue();
  if (!value.includes("Backend Engineer - Acme Fintech")) {
    throw new Error("El botón de ejemplo no cargó la descripción.");
  }

  const heightBefore = (await textarea.boundingBox())?.height ?? 0;
  await textarea.fill(
    Array.from({ length: 200 }, (_, index) => `line ${index}`).join("\n"),
  );
  await page.waitForTimeout(100);
  const heightAfter = (await textarea.boundingBox())?.height ?? 0;
  if (Math.abs(heightBefore - heightAfter) > 2) {
    throw new Error("El textarea cambió de alto con un texto largo.");
  }
  await page.getByRole("button", { name: /cargar ejemplo/i }).click();

  const generate = page.getByRole("button", { name: /generar cv/i });
  if (await generate.isDisabled()) {
    throw new Error("El botón de generar quedó deshabilitado con texto.");
  }

  await page.screenshot({
    path: path.join(root, "artifacts", "smoke.png"),
    fullPage: true,
  });
  await electronApp.close();
  console.log("Smoke check OK");
})().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
