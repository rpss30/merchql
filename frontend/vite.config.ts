import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  // In development, Vite serves the page and passes API calls on to FastAPI.
  server: { proxy: { "/api": "http://127.0.0.1:8010" } },
  test: { environment: "jsdom", setupFiles: "./src/test-setup.ts" },
});
