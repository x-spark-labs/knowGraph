import { expect, test } from "@playwright/test";

test("search to detail and copy an example", async ({ page, context }) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await page.goto("/");

  const input = page.getByPlaceholder(/搜索命令名/);
  await input.fill("grep");
  await input.press("Enter");

  const firstResult = page.locator(".result-item").first();
  await expect(firstResult).toContainText("grep");
  await firstResult.click();

  await expect(page.getByRole("heading", { level: 1, name: "grep" })).toBeVisible();
  const copyButton = page.getByRole("button", { name: "复制" }).first();
  await expect(copyButton).toBeVisible();
  await copyButton.click();
  await expect(copyButton).toHaveText("已复制");
});

test("graph explorer loads canvas and finds a path", async ({ page }) => {
  await page.goto("/graph");
  await expect(page.locator(".graph-canvas canvas").first()).toBeVisible();

  await page.getByRole("combobox").selectOption("path");
  await page.getByRole("button", { name: "查找路径" }).click();

  const chips = page.locator(".chips").first();
  await expect(chips).toBeVisible();
  await expect(chips).toContainText("grep");
  await expect(chips).toContainText("sort");
});

test("language toggle switches navigation", async ({ page }) => {
  await page.goto("/");
  const firstNav = page.locator("nav a").first();
  await expect(firstNav).toHaveText("首页");

  await page.getByRole("button", { name: "EN" }).click();
  await expect(firstNav).toHaveText("Home");

  await page.getByRole("button", { name: "中文" }).click();
  await expect(firstNav).toHaveText("首页");
});

test("cheat sheets are served from the knowledge pack", async ({ page }) => {
  await page.goto("/cheatsheets");
  await expect(page.getByRole("heading", { name: "日志排查" })).toBeVisible();
  await expect(page.getByRole("button", { name: "复制" }).first()).toBeVisible();
});

test("mobile navigation menu", async ({ page }) => {
  await page.setViewportSize({ width: 480, height: 800 });
  await page.goto("/");
  await expect(page.locator("nav")).toBeHidden();
  await page.getByRole("button", { name: "菜单" }).click();
  await expect(page.locator("nav")).toBeVisible();
  await page.getByRole("link", { name: "分类" }).click();
  await expect(page).toHaveURL(/\/browse/);
});

test("deep pack source section renders when installed", async ({ page }) => {
  await page.goto("/");
  const hasSource = await page.evaluate(async () => {
    const injected =
      (window as unknown as { __KNOWGRAPH_TOKEN__?: string }).__KNOWGRAPH_TOKEN__ ?? "";
    const response = await fetch("/api/commands/grep", {
      headers: { "X-KnowGraph-Token": injected },
    });
    const data = await response.json();
    return Boolean(data.source_analysis);
  });
  test.skip(!hasSource, "deep pack not installed");
  await page.goto("/c/grep");
  await page.getByRole("tab", { name: "完整参考" }).click();
  await expect(page.getByRole("heading", { name: "源码结构" })).toBeVisible();
});

test("settings shows pack and graph engine", async ({ page }) => {
  await page.goto("/settings");
  await expect(page.getByText("知识包")).toBeVisible();
  await expect(page.getByText(/kuzu|sqlite-cte/).first()).toBeVisible();
});

test("detail refresh updates local data", async ({ page }) => {
  await page.goto("/c/ls");
  const refreshButton = page.getByRole("button", { name: "刷新本机信息" });
  await expect(refreshButton).toBeVisible();
  await refreshButton.click();
  await expect(page.getByRole("button", { name: "刷新本机信息" })).toBeEnabled({
    timeout: 20_000,
  });
  await expect(page.locator(".error-banner")).toHaveCount(0);
});

test("import sources, preview the call graph and export markdown", async ({ page }) => {
  await page.goto("/import-export");
  await page.setInputFiles(".io-drop input[type=file]", {
    name: "sample.c",
    mimeType: "text/x-c",
    buffer: Buffer.from(
      "static int helper(void) { return 1; }\n" +
        "static int worker(void) { return helper(); }\n" +
        "int main(void) { return worker(); }\n",
    ),
  });
  await page.getByRole("button", { name: "分析源码" }).click();
  await expect(page.locator(".io-stats")).toContainText("函数: 3");
  await expect(page.locator(".mindmap-node").first()).toBeVisible();
  await expect(page.locator(".function-note").first()).toContainText("helper()");

  const downloadPromise = page.waitForEvent("download");
  await page.getByRole("button", { name: "导出文件" }).click();
  const download = await downloadPromise;
  expect(download.suggestedFilename()).toBe("sample-call-graph.md");
});

test("load an installed command into the import/export preview", async ({ page }) => {
  await page.goto("/import-export");
  const select = page.locator("#io-installed");
  const loaded = await select
    .waitFor({ state: "visible", timeout: 5000 })
    .then(() => true)
    .catch(() => false);
  test.skip(!loaded, "deep pack not installed");
  await page.selectOption("#io-installed", "cmp");
  await page.getByRole("button", { name: "载入" }).click();
  await expect(page.locator(".function-notes")).toContainText("cmp()");
  await expect(page.locator(".mindmap-node").first()).toBeVisible();
});

test("call graph selection highlights the call path", async ({ page }) => {
  await page.goto("/import-export");
  const select = page.locator("#io-installed");
  const loaded = await select
    .waitFor({ state: "visible", timeout: 5000 })
    .then(() => true)
    .catch(() => false);
  test.skip(!loaded, "deep pack not installed");
  await page.selectOption("#io-installed", "cmp");
  await page.getByRole("button", { name: "载入" }).click();
  await page.waitForSelector(".mindmap-node");
  await page.locator(".function-note").filter({ hasText: "block_compare()" }).click();
  await expect(page.locator(".path-banner")).toContainText("main → cmp → block_compare");
  await expect(page.locator(".function-note.is-active")).toContainText("block_compare()");
  await expect(page.locator(".mindmap-node.is-selected")).toHaveCount(1);
});

test("more menu holds low-frequency pages and supports keyboard", async ({ page }) => {
  await page.goto("/");
  const visibleLinks = await page.locator("nav a:visible").allTextContents();
  expect(visibleLinks).toEqual(["首页", "分类", "图谱", "速查表"]);

  const trigger = page.getByRole("button", { name: "更多" });
  await expect(trigger).toHaveAttribute("aria-haspopup", "menu");
  await expect(trigger).toHaveAttribute("aria-expanded", "false");
  await trigger.click();
  await expect(trigger).toHaveAttribute("aria-expanded", "true");
  const menu = page.getByRole("menu");
  await expect(menu).toBeVisible();
  const items = menu.getByRole("menuitem");
  await expect(items).toHaveCount(3);
  await expect(items.nth(0)).toHaveText("导入 / 导出");
  await expect(items.nth(1)).toHaveText("设置");
  await expect(items.nth(2)).toHaveText("关于");
  await expect(items.nth(0)).toBeFocused();
  await page.keyboard.press("ArrowDown");
  await expect(items.nth(1)).toBeFocused();
  await page.keyboard.press("ArrowUp");
  await expect(items.nth(0)).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(menu).toHaveCount(0);
  await expect(trigger).toBeFocused();

  await trigger.click();
  await page.getByRole("menuitem", { name: "设置" }).click();
  await expect(page).toHaveURL(/\/settings/);
  await expect(page.getByRole("menu")).toHaveCount(0);

  await trigger.click();
  await page.locator("h1").click();
  await expect(page.getByRole("menu")).toHaveCount(0);
});
