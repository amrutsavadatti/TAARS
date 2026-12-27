/// <reference types="vitest/config" />
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// The app and the API share an address, so the login cookie is sent and the
// API's cross-origin rules stay closed (PRD section 14). In development Vite
// forwards /api to the backend.
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5174,
    strictPort: true,
    proxy: { "/api": process.env.API_URL ?? "http://127.0.0.1:8010" },
  },
  test: { environment: "jsdom" },
});
