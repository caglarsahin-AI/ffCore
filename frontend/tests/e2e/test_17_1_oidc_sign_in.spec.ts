import { expect, test } from "@playwright/test";

import en from "../../messages/en.json";

// 17-3: sign-in with the organisation account against the compose fake-oidc provider (no
// provider screen: its authorize step redirects at once). The fake's identity is in the group
// mapped to the oidc project as user/read (global-setup.ts), so it lands in the chat only.
test.describe.configure({ mode: "serial" });

test("test_17_1_oidc_sign_in_chat_only: the organisation button signs in, the console redirects to the chat", async ({
  page,
  context,
}) => {
  await page.goto("/login");
  await page.getByTestId("login-oidc").click();
  await expect(page).toHaveURL(/\/chat$/);
  expect((await context.cookies()).map((c) => c.name)).toContain("ffcore_session");
  // the provider's code never stays in the address bar or the history entry
  expect(page.url()).not.toContain("code=");
  await page.goto("/overview");
  await expect(page).toHaveURL(/\/chat$/);
  await page.goto("/users");
  await expect(page).toHaveURL(/\/chat$/);
});

test("test_17_2_callback_errors: the provider's refusal and a broken address sign nobody in", async ({
  page,
  context,
}) => {
  await page.goto("/login/callback?error=access_denied&state=e2e-unknown-state");
  await expect(page.getByTestId("login-callback-error")).toContainText(en.Errors.oidcIdpError);
  await page.goto("/login/callback?state=only-a-state");
  await expect(page.getByTestId("login-callback-error")).toBeVisible();
  await page.goto("/login/callback?code=stolen-code&state=not-from-this-browser");
  await expect(page.getByTestId("login-callback-error")).toContainText(en.Errors.oidcStateInvalid);
  expect((await context.cookies()).map((c) => c.name)).not.toContain("ffcore_session");
  await page.getByTestId("login-callback-retry").click();
  await expect(page).toHaveURL(/\/login$/);
});
