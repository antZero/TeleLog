import { defineConfig } from "vite";
export default defineConfig({
  define: { "process.env.NODE_ENV": JSON.stringify("production") },
  build: {
    license: { fileName: "licenses.txt" },
    outDir: "../src/telelog/static",
    emptyOutDir: true,
    rolldownOptions: {
      input: "src/main.tsx",
      output: {
        entryFileNames: "settings.js",
        assetFileNames: "settings.[ext]",
      },
    },
  },
});
