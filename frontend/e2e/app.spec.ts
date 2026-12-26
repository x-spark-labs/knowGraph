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

test("import sources, preview the call graph and export a renamed markdown", async ({ page }) => {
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
  await expect(page.locator("#io-filename")).toHaveValue("sample-call-graph");
  await expect(page.locator(".io-filename-ext")).toHaveText(".md");

  await page.locator("#io-filename").fill("运行报告");
  const downloadPromise = page.waitForEvent("download");
  await page.getByRole("button", { name: "导出文件" }).click();
  const download = await downloadPromise;
  expect(download.suggestedFilename()).toBe("运行报告.md");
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

test("settings masks the token until revealed", async ({ page }) => {
  await page.goto("/settings");
  const input = page.locator("#settings-token");
  await expect(input).toHaveAttribute("type", "password");
  await page.getByRole("button", { name: "显示令牌" }).click();
  await expect(input).toHaveAttribute("type", "text");
  await page.getByRole("button", { name: "隐藏令牌" }).click();
  await expect(input).toHaveAttribute("type", "password");
});

test("call graph expanded view closes on Escape without leaving the page", async ({ page }) => {
  await page.goto("/c/grep");
  await page.getByRole("tab", { name: "完整参考" }).click();
  const hasGraph = await page
    .locator(".mindmap")
    .waitFor({ timeout: 3000 })
    .then(() => true)
    .catch(() => false);
  test.skip(!hasGraph, "deep pack not installed");
  await page.getByRole("button", { name: "放大视图" }).click();
  await expect(page.locator(".mindmap.is-expanded")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.locator(".mindmap.is-expanded")).toHaveCount(0);
  await expect(page).toHaveURL(/\/c\/grep/);
});

test("home search modes filter by command and by function", async ({ page }) => {
  await page.goto("/");
  const modes = page.locator(".search-modes button");
  await expect(modes).toHaveText(["搜索", "按功能", "按命令"]);
  await page.getByRole("tab", { name: "按命令" }).click();
  const input = page.locator(".hero-search input");
  await expect(input).toHaveAttribute("placeholder", /输入命令名/);
  await input.fill("rep");
  await input.press("Enter");
  await expect(page.locator(".result-item strong").first()).toHaveText("grep");
  await page.getByRole("tab", { name: "按功能" }).click();
  await expect(input).toHaveAttribute("placeholder", /描述你想完成的任务/);
  await input.fill("查找文件");
  await input.press("Enter");
  await expect(page.locator(".result-item strong").first()).toBeVisible();
});

test("import file list accumulates, skips duplicates and infers the command name", async ({ page }) => {
  await page.goto("/import-export");
  const fileA = {
    name: "alpha.c",
    mimeType: "text/x-c",
    buffer: Buffer.from("static int a(void) { return 1; }\nint main(void) { return a(); }\n"),
  };
  const fileB = {
    name: "beta.h",
    mimeType: "text/x-c",
    buffer: Buffer.from("static int b(void);\n"),
  };
  const input = ".io-drop input[type=file]";
  await page.setInputFiles(input, [fileA]);
  await expect(page.locator(".io-files li")).toHaveCount(1);
  await page.setInputFiles(input, [fileB]);
  await expect(page.locator(".io-files li")).toHaveCount(2);
  await page.setInputFiles(input, [fileA]);
  await expect(page.locator(".io-files li")).toHaveCount(2);
  await expect(page.locator(".io-file-note")).toContainText("跳过");
  await expect(page.locator("#io-command")).toHaveCount(0);
  await expect(page.locator(".io-auto-hint")).toContainText("自动识别");
  await page.locator(".io-file-remove").first().click();
  await expect(page.locator(".io-files li")).toHaveCount(1);
  await expect(page.locator(".io-files")).not.toContainText("alpha.c");
  await page.setInputFiles(input, [fileA]);
  await expect(page.locator(".io-files li")).toHaveCount(2);
  await page.getByRole("button", { name: "分析源码" }).click();
  await expect(page.locator(".preview-name")).toHaveText("alpha");
});

test("graph explorer shows node/line legend and the similarity guide", async ({ page }) => {
  await page.goto("/graph");
  await page.waitForSelector(".graph-canvas canvas");
  await expect(page.locator(".legend-line")).toHaveCount(6);
  await expect(page.locator(".graph-help")).toContainText("Jaccard");
  await expect(page.locator(".graph-help")).toContainText("圆形 = 命令");
});

test("detail examples show prototype, purpose and a real reference command", async ({ page }) => {
  await page.goto("/c/grep");
  const card = page.locator(".example-card").first();
  await expect(card.locator(".example-label")).toHaveText(["原型", "作用", "参照"]);
  await expect(card).toContainText("在文件中查找模式");
  await expect(card.locator(".hl-command")).toContainText('grep "error" file1.txt file2.txt');
  await expect(card.locator(".hl-command")).not.toContainText("{{");
});

test("example purpose follows the language toggle", async ({ page }) => {
  await page.goto("/c/cmp");
  const card = page.locator(".example-card").first();
  await expect(card.locator(".example-purpose")).toContainText("输出两个文件首个差异的字符和行号");
  await page.getByRole("button", { name: "EN" }).click();
  await expect(card.locator(".example-purpose")).toContainText(
    "Output char and line number of the first difference between two files",
  );
  await expect(card.locator(".example-label").first()).toHaveText("Template");
});
