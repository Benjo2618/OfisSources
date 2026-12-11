import { readdirSync, readFileSync, statSync, writeFileSync } from "node:fs";
import { join } from "node:path";

const root = process.argv[2];
if (!root) throw new Error("usage: node locales.mjs <locales dir>");

const renamer = (english) => {
  const rename = (value) => {
    if (typeof value === "string") {
      const article = english ? value.replace(/\b([Aa]) Plane\b/g, "$1n Ofis") : value;
      return article.replace(/\bPlane\b/g, "Ofis");
    }
    if (Array.isArray(value)) return value.map(rename);
    if (value && typeof value === "object") return Object.fromEntries(Object.entries(value).map(([k, v]) => [k, rename(v)]));
    return value;
  };
  return rename;
};

let files = 0;
const walk = (dir) => {
  for (const name of readdirSync(dir)) {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) walk(path);
    else if (name.endsWith(".json")) {
      const before = readFileSync(path, "utf8");
      const rename = renamer(path.split(/[\\/]/).includes("en"));
      const after = `${JSON.stringify(rename(JSON.parse(before)), null, 2)}\n`;
      if (/\bPlane\b/.test(after.replace(/"[^"]*":/g, ""))) throw new Error(`${path} still says Plane`);
      if (after !== `${JSON.stringify(JSON.parse(before), null, 2)}\n`) {
        writeFileSync(path, after);
        files += 1;
      }
    }
  }
};
walk(root);
if (files === 0) throw new Error(`no translation under ${root} mentions Plane`);
console.log(`locales: ${files} translation files renamed to Ofis`);
