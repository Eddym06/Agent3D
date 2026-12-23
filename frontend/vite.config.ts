import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

const api = `http://127.0.0.1:${process.env.AGENT3D_PORT ?? 8100}`;

export default defineConfig({
  plugins: [react()],
  server: {
    host: "127.0.0.1",
    port: Number(process.env.AGENT3D_WEB_PORT ?? 5180),
    strictPort: true,
    proxy: { "/api": { target: api, ws: true } },
  },
  build: { target: "es2024", chunkSizeWarningLimit: 1500 },
  test: { environment: "jsdom", include: ["src/**/*.test.{ts,tsx}"] },
});
