import fs from "node:fs";
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  define: { __FRAMES__: JSON.stringify(fs.readdirSync(new URL("./public/film", import.meta.url)).map((f) => parseInt(f)).filter((n) => n >= 0)) },
  plugins: [react()],
  server: { fs: { allow: [".."] } }, // results/ lives next to site/
  build: { target: "es2022", assetsInlineLimit: 2048 },
});
