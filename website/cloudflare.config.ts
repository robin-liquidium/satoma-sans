import { defineConfig } from "cf/config";

export default defineConfig({
  worker: {
    name: "satoma-sans",
    compatibilityDate: "2026-09-09",
    workersDev: true,
    // Matches the live Worker, where preview URLs are on.
    previewUrls: true,
    assets: {
      notFoundHandling: "404-page",
    },
    domains: ["satoma.robin.build"],
  },
});
