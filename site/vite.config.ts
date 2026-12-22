import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: { fs: { allow: [".."] } }, // results/ lives next to site/
  build: { target: "es2022", assetsInlineLimit: 2048 },
});
