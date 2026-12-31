import { fileURLToPath } from "node:url";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// In development, run `devdoctor ui --port 8765 --no-browser` alongside Vite.
const backend = process.env.DEVDOCTOR_BACKEND ?? "http://127.0.0.1:8765";
const proxy = { target: backend, changeOrigin: true, headers: { origin: backend } };

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
  server: { host: "127.0.0.1", port: 5173, proxy: { "/api": proxy, "/auth": proxy } },
  build: { outDir: "../src/devsetup_doctor/web/dist", emptyOutDir: true },
  test: { environment: "jsdom", setupFiles: "./src/test/setup.ts", css: false },
});
