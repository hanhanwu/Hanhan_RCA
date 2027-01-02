import { existsSync, readFileSync } from "node:fs";
import { defineConfig } from "vite";

const resetId = new URL("./.operator/reset-id.json", import.meta.url);

export default defineConfig({
  define: {
    __KNOWWHY_RESET_ID__: existsSync(resetId)
      ? JSON.stringify(JSON.parse(readFileSync(resetId, "utf8")))
      : '""',
  },
  server: {
    fs: {
      deny: [".env", ".env.*", "*.{crt,pem}", "**/.git/**", "**/.operator/**"],
    },
  },
});
