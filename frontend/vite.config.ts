import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";
import tailwind from "@tailwindcss/vite";

export default defineConfig(({ mode }) => {
  const target = loadEnv(mode, ".").VITE_API_TARGET || "http://127.0.0.1:8010";
  return {
    plugins: [react(), tailwind()],
    server: {
      host: "localhost",
      port: 5175,
      strictPort: true,
      proxy: { "/health": target, "/api": target, "/ws": { target, ws: true } },
    },
  };
});
