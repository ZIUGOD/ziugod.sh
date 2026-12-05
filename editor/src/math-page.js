// Entry point of static/core/js/math.js: typesets the formulas of a rendered
// note. Without JavaScript the TeX source stays readable.

import { typeset } from "./typeset.js";

for (const element of document.querySelectorAll(".md-math")) {
    typeset(element, element.textContent, element.classList.contains("md-math-block"));
    element.classList.add("md-math-ready");
}
