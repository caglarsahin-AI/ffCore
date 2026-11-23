import { expect, test } from "@playwright/test";

import en from "../../messages/en.json";
import { PASSWORD, fixture } from "./fixtures";
import { signIn } from "./support";

// 17-3: CSV import from the users screen (dry run report with line numbers → apply → temporary
// password once), then the new account's first sign-in is held on the password screen.
test("test_17_3_import_then_forced_password", async ({ page, browser }) => {
  const { superadmin, alpha, run } = fixture();
  const email = `e2e-imported-${run}@example.org`;
  await signIn(page, superadmin.email);
  await page.goto("/users");
  await expect(page.getByTestId("users-table")).toBeVisible();

  const csv = [
    "email,full_name,role,access,project_keys",
    `${email},E2E Imported,analyst,edit,${alpha.key}`,
    "not-an-email,Broken Row,analyst,edit,",
    "",
  ].join("\n");
  await page.getByTestId("users-import-file").setInputFiles({
    name: "users.csv",
    mimeType: "text/csv",
    buffer: Buffer.from(csv),
  });
  await page.getByTestId("users-import-check").click();
  await expect(page.getByTestId("import-row-2")).toContainText(email);
  await expect(page.getByTestId("import-row-3")).toContainText("3");
  await expect(page.getByTestId("import-row-3")).toContainText(en.Users.import.rowCodes.invalid_email);
  await expect(page.getByTestId("import-row-2")).not.toContainText(en.Users.import.passwordLabel);

  await page.getByTestId("users-import-apply").click();
  await expect(page.getByTestId("import-passwords-once")).toBeVisible();
  const temporary = (await page.getByTestId("import-password-2").textContent())?.trim() ?? "";
  expect(temporary.length).toBeGreaterThanOrEqual(12);
  // shown once: a reload of the users screen has no password anywhere
  await page.reload();
  await expect(page.getByTestId("users-table")).toBeVisible();
  await expect(page.getByText(temporary)).toHaveCount(0);

  const fresh = await browser.newContext();
  const other = await fresh.newPage();
  await other.goto("/login");
  await other.getByLabel("Email").fill(email);
  await other.locator("#password").fill(temporary);
  await other.locator('form[data-testid="login-form"] button[type="submit"]').click();
  await expect(other).toHaveURL(/\/account\/password$/);
  await other.goto("/overview");
  await expect(other).toHaveURL(/\/account\/password$/);
  await other.getByLabel(en.Password.current).fill(temporary);
  await other.getByLabel(en.Password.new, { exact: true }).fill(`${PASSWORD}-changed`);
  await other.getByLabel(en.Password.confirm).fill(`${PASSWORD}-changed`);
  await other.getByTestId("password-form").locator('button[type="submit"]').click();
  await expect(other).toHaveURL(/\/overview$/);
  await fresh.close();
});
