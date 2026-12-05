// TeX to MathML (Temml), used by the editor and by the reading page so a formula
// looks the same in both.

import temml from "temml";

export function typeset(element, tex, display) {
    temml.render(tex, element, {
        displayMode: display,
        throwOnError: false,
        // Note text is untrusted: no links, images or raw attributes from TeX.
        trust: false,
        maxExpand: 500,
        maxSize: [20, 200],
    });
}
