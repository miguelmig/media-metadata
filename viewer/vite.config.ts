import path from "node:path";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";
import { resultsPlugin } from "./server/plugin";

// The viewer reads the pipeline's outputs straight from disk. Override the locations with
// CM_DATA_DIR / CM_CACHE_DIR when the results live somewhere other than the repo root.
const root = path.resolve(__dirname, "..");

export default defineConfig({
  plugins: [
    react(),
    resultsPlugin({
      dataDir: path.resolve(process.env.CM_DATA_DIR ?? path.join(root, "data")),
      cacheDir: path.resolve(process.env.CM_CACHE_DIR ?? path.join(root, ".cache")),
    }),
  ],
  server: { port: 5173 },
});
