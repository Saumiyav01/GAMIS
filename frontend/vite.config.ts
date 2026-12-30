import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Relative base so the built site works from any path (Vercel root or a GitHub Pages project subpath).
export default defineConfig({ base: "./", plugins: [react()] });
