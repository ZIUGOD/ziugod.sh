// Copies Temml's stylesheet and its one font next to the other static files, so
// formulas need no CDN. Both are committed, like the bundles.

import { copyFile, mkdir } from "node:fs/promises";

const from = new URL("../node_modules/temml/dist/", import.meta.url);
const to = new URL("../../ziugod/static/vendor/temml/", import.meta.url);

await mkdir(to, { recursive: true });
for (const [source, target] of [
    ["Temml-Local.css", "temml.css"],
    ["Temml.woff2", "Temml.woff2"],
]) {
    await copyFile(new URL(source, from), new URL(target, to));
}
