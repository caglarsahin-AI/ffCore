import { expect, test } from "@playwright/test";

import en from "../../messages/en.json";
import { fixture } from "./fixtures";
import { signIn } from "./support";

// 17-3: the users screen's account actions: link a local account to the organisation account
// (OIDC), take it back before its first sign-in (temporary password once), turn it off and on.
test("test_17_4_users_link_unlink_toggle", async ({ page }) => {
  const { superadmin, identityTarget } = fixture();
  await signIn(page, superadmin.email);
  await page.goto("/users");
  const row = page.getByTestId(`user-${identityTarget.email}`);
  await expect(row.getByTestId("user-source")).toHaveText(en.Users.sources.local);

  await row.getByTestId("user-link-oidc").click();
  await page.getByTestId("user-link-confirm").click();
  await expect(row.getByTestId("user-source")).toHaveText(en.Users.sources.oidc);

  await row.getByTestId("user-unlink").click();
  await page.getByTestId("user-unlink-confirm").click();
  await expect(page.getByTestId("user-temporary-password")).toBeVisible();
  // r2 (R-17-0019 MINOR-3): the temporary password can be copied
  await expect(page.getByTestId("user-temporary-password").getByRole("button", { name: en.Users.copy })).toBeVisible();
  await expect(row.getByTestId("user-source")).toHaveText(en.Users.sources.local);
  await page.getByTestId("user-temporary-password-done").click();
  await expect(page.getByTestId("user-temporary-password")).toHaveCount(0);

  await row.getByTestId("user-active").click();
  await expect(row.getByTestId("user-status")).toHaveText(en.Users.status.inactive);
  await row.getByTestId("user-active").click();
  await expect(row.getByTestId("user-status")).toHaveText(en.Users.status.active);

  // r2 (R-17-0019 MAJOR-1, K-17-0034 A): your own account cannot be turned off from here
  const own = page.getByTestId(`user-${superadmin.email}`);
  await expect(own.getByTestId("user-active")).toBeDisabled();
  await expect(own.getByTestId("user-active-why")).toHaveText(en.Users.turnOffBlocked.self);
});

test("test_17_4_users_read_only_superadmin", async ({ page }) => {
  const { reader, identityTarget } = fixture();
  await signIn(page, reader.email);
  await page.goto("/users");
  const row = page.getByTestId(`user-${identityTarget.email}`);
  await expect(row.getByTestId("user-active")).toBeDisabled();
  await expect(page.getByTestId("users-import-check")).toBeDisabled();
});
