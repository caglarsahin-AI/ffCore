import { expect, test } from "@playwright/test";

import en from "../../messages/en.json";
import { OIDC_USER, fixture } from "./fixtures";
import { selectProject, signIn } from "./support";

// 17-3: a project admin manages its own group mappings in project settings; in read mode it
// cannot; the superadmin's identity screen shows the providers, their test and every mapping.
test("test_17_5_project_admin_mappings", async ({ page, context, baseURL }) => {
  const { projectAdmin, alpha, beta, run } = fixture();
  const group = `e2e-group-${run}`;
  await signIn(page, projectAdmin.email);
  await selectProject(context, baseURL!, alpha.id);
  await page.goto("/settings");
  const section = page.getByTestId("identity-mappings");
  await expect(section).toBeVisible();
  await section.getByTestId("mapping-provider").selectOption("oidc");
  await section.getByTestId("mapping-group").fill(group);
  await section.getByTestId("mapping-role").selectOption("user");
  await section.getByTestId("mapping-access").selectOption("read");
  await section.getByTestId("mapping-add").click();
  const row = section.getByTestId(`mapping-${group}`);
  await expect(row).toContainText(en.Access.roles.user);
  await row.getByTestId("mapping-remove").click();
  await expect(section.getByTestId(`mapping-${group}`)).toHaveCount(0);

  await selectProject(context, baseURL!, beta.id);
  await page.goto("/settings");
  await expect(page.getByTestId("identity-mappings").getByTestId("mapping-add")).toBeDisabled();
});

test("test_17_5_identity_screen", async ({ page }) => {
  const { superadmin, oidc } = fixture();
  await signIn(page, superadmin.email);
  await page.goto("/identity");
  await expect(page.getByTestId("provider-local")).toContainText(en.Identity.enabled);
  await expect(page.getByTestId("provider-ldap")).toContainText(en.Identity.disabled);
  const card = page.getByTestId("provider-oidc");
  await expect(card).toContainText(en.Identity.enabled);
  await expect(card).toContainText("fake-oidc");
  await card.getByTestId("provider-test").click();
  await expect(card.getByTestId("provider-test-result")).toContainText(en.Identity.testOk);
  const mappings = page.getByTestId("identity-all-mappings");
  await expect(mappings.getByTestId(`mapping-${OIDC_USER.group}`).first()).toBeVisible();
  await expect(mappings).toContainText(oidc.key);
});
