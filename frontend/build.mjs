import { copyFileSync, cpSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";

// Only the public API origin is embedded in the static site.
const origin = process.env.API_ORIGIN;
if (!origin || !origin.startsWith("https://") || new URL(origin).origin !== origin) {
  throw new Error("Set API_ORIGIN to the HTTPS API origin without a trailing slash.");
}
const html = readFileSync("index.html", "utf8");
mkdirSync("dist", { recursive: true });
writeFileSync("dist/index.html", html.replace("http://127.0.0.1:8000", origin));
for (const file of ["app.js", "style.css"]) copyFileSync(file, "dist/" + file);
cpSync("assets", "dist/assets", { recursive: true });
