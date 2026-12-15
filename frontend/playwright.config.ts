import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./e2e",
  timeout: 30_000,
  fullyParallel: false,
  use: {
    baseURL: "http://127.0.0.1:8796",
    headless: true,
  },
  webServer: {
    command:
      "../.venv/bin/knowgraph serve --host 127.0.0.1 --port 8796 --token e2e-ui " +
      "--knowledge-db ../data/knowledge.db --graph-db ../data/graph.db " +
      "--local-db /tmp/kg_playwright_local.db",
    url: "http://127.0.0.1:8796/",
    reuseExistingServer: true,
    timeout: 30_000,
  },
});
