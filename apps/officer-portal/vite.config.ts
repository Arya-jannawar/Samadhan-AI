import { loadEnv } from "vite";
import { defineConfig } from "vitest/config";
import tailwind from "@tailwindcss/vite";
const mode = loadEnv("development", ".", "SAMADHAN_LOCAL_PORTS").SAMADHAN_LOCAL_PORTS;
const judging = mode === "judging";
const browserTest = mode === "browser-test";
export default defineConfig({
  cacheDir: browserTest ? "node_modules/.vite-browser-officer" : undefined,
  plugins: [tailwind()],
  server: {
    host: "127.0.0.1",
    port: browserTest ? 5294 : judging ? 5194 : 5174,
    strictPort: true,
    proxy: { "/api": { target: browserTest ? "http://127.0.0.1:8290" : judging ? "http://127.0.0.1:8190" : "http://127.0.0.1:8000" } },
  },
  test: { environment: "jsdom", setupFiles: ["./src/test/setup.ts"] },
});
