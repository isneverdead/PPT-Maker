import { defineConfig } from "cf/config";

import * as entrypoint from "./src/index.ts" with { type: "cf-worker" };

export default defineConfig({
  worker: {
    name: "ppt-maker-site",
    entrypoint,
    compatibilityDate: "2026-12-01",
    domains: ["ppt.stepphanie.com"],
  },
});
