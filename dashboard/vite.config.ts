import { defineConfig, type Plugin } from "vite";
import react from "@vitejs/plugin-react";

function socialImage(): Plugin {
  let imageUrl: string;

  return {
    name: "solar-sweeper-social-image",
    configResolved({ base, env }) {
      const assetPath = `${base}brand/social/og-image-1200x630.png`;
      imageUrl = env.VITE_SITE_URL ? new URL(assetPath, env.VITE_SITE_URL).href : assetPath;
    },
    transformIndexHtml() {
      return [
        { tag: "meta", attrs: { property: "og:image", content: imageUrl } },
        { tag: "meta", attrs: { name: "twitter:image", content: imageUrl } }
      ];
    }
  };
}

export default defineConfig({
  plugins: [react(), socialImage()],
  server: {
    proxy: {
      "/api": { target: "http://127.0.0.1:8000", changeOrigin: false },
      "/ws": { target: "ws://127.0.0.1:8000", ws: true },
    },
  },
});
