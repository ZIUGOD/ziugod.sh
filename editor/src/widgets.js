// DOM for the pieces of syntax that the live preview replaces. Nothing here
// builds HTML from strings: note text only ever reaches the page as text nodes.

import { WidgetType } from "@codemirror/view";

import { typeset } from "./typeset.js";

function element(tag, className, text) {
    const node = document.createElement(tag);
    if (className) {
        node.className = className;
    }
    if (text !== undefined) {
        node.textContent = text;
    }
    return node;
}

// "---" drawn as a horizontal rule.
export class RuleWidget extends WidgetType {
    eq() {
        return true;
    }
    toDOM() {
        const rule = element("span", "cm-md-hr");
        rule.setAttribute("aria-hidden", "true");
        return rule;
    }
}

// "-", "*" or "+" drawn as a bullet.
export class BulletWidget extends WidgetType {
    eq() {
        return true;
    }
    toDOM() {
        return element("span", "cm-md-bullet", "•");
    }
}

// "[ ]" / "[x]" drawn as a checkbox that toggles the text when clicked.
export class CheckboxWidget extends WidgetType {
    constructor(checked) {
        super();
        this.checked = checked;
    }
    eq(other) {
        return other.checked === this.checked;
    }
    toDOM(view) {
        const box = element("input", "cm-md-checkbox");
        box.type = "checkbox";
        box.checked = this.checked;
        box.setAttribute("aria-label", this.checked ? "Mark task as open" : "Mark task as done");
        // Keep the cursor where it is: clicking the box must not reveal the source.
        box.addEventListener("mousedown", (event) => event.preventDefault());
        box.addEventListener("click", (event) => {
            event.preventDefault();
            const from = view.posAtDOM(box);
            const line = view.state.doc.lineAt(from);
            const match = /\[([ xX])\]/.exec(line.text.slice(from - line.from));
            if (!match) {
                return;
            }
            const at = from + match.index + 1;
            view.dispatch({
                changes: { from: at, to: at + 1, insert: match[1] === " " ? "x" : " " },
                userEvent: "input.toggle-task",
            });
        });
        return box;
    }
    ignoreEvent() {
        return true;
    }
}

// The language name shown in place of the opening fence.
export class CodeLabelWidget extends WidgetType {
    constructor(language) {
        super();
        this.language = language;
    }
    eq(other) {
        return other.language === this.language;
    }
    toDOM() {
        return element("span", "cm-md-code-lang", this.language);
    }
}

// "[!type]" at the start of a callout.
export class CalloutWidget extends WidgetType {
    constructor(group, label) {
        super();
        this.group = group;
        this.label = label;
    }
    eq(other) {
        return other.group === this.group && other.label === this.label;
    }
    toDOM() {
        return element("span", `cm-md-callout-label cm-md-callout-label-${this.group}`, this.label);
    }
}

// A formula, shown typeset while the cursor is elsewhere.
export class MathWidget extends WidgetType {
    constructor(tex, display) {
        super();
        this.tex = tex;
        this.display = display;
    }
    eq(other) {
        return other.tex === this.tex && other.display === this.display;
    }
    toDOM(view) {
        const node = element("span", this.display ? "md-math md-math-block" : "md-math");
        typeset(node, this.tex, this.display);
        // Clicking the formula puts the cursor in it, which brings the TeX back.
        node.addEventListener("mousedown", (event) => {
            event.preventDefault();
            view.focus();
            view.dispatch({ selection: { anchor: view.posAtDOM(node) }, scrollIntoView: true });
        });
        return node;
    }
    ignoreEvent() {
        return true;
    }
}

// "![alt](https://…)" shown as the picture, as on the page.
export class ImageWidget extends WidgetType {
    constructor(source, alt, width, height) {
        super();
        this.source = source;
        this.alt = alt;
        this.width = width;
        this.height = height;
    }
    eq(other) {
        return (
            other.source === this.source &&
            other.alt === this.alt &&
            other.width === this.width &&
            other.height === this.height
        );
    }
    toDOM(view) {
        const image = element("img", "cm-md-image");
        image.referrerPolicy = "no-referrer";
        image.alt = this.alt;
        if (this.width) {
            image.width = Number(this.width);
        }
        if (this.height) {
            image.height = Number(this.height);
        }
        image.addEventListener("load", () => view.requestMeasure());
        image.addEventListener("mousedown", (event) => {
            event.preventDefault();
            view.focus();
            view.dispatch({ selection: { anchor: view.posAtDOM(image) }, scrollIntoView: true });
        });
        image.src = this.source;
        return image;
    }
    ignoreEvent() {
        return true;
    }
}

function appendSegments(parent, segments) {
    for (const segment of segments) {
        if (segment.tag === undefined) {
            parent.append(document.createTextNode(segment.text));
        } else {
            const child = element(segment.tag, segment.className);
            if (segment.tex !== undefined) {
                typeset(child, segment.tex, false);
            }
            appendSegments(child, segment.children);
            parent.append(child);
        }
    }
}

// A whole table, shown as a grid while the cursor is elsewhere. Clicking a cell
// puts the cursor in it, which brings the source back.
export class TableWidget extends WidgetType {
    constructor(source, model) {
        super();
        this.source = source;
        this.model = model;
    }
    eq(other) {
        return other.source === this.source;
    }
    toDOM(view) {
        const wrapper = element("div", "cm-md-tablewrap");
        const table = element("table", "cm-md-grid");
        const head = element("thead");
        const body = element("tbody");

        this.model.rows.forEach((row, index) => {
            const tr = element("tr");
            row.forEach((cell, column) => {
                const td = element(index === 0 ? "th" : "td");
                const align = this.model.aligns[column];
                if (align) {
                    td.style.textAlign = align;
                }
                // Offset inside the table: stays valid when text above changes.
                td.dataset.offset = String(cell.offset);
                appendSegments(td, cell.segments);
                tr.append(td);
            });
            (index === 0 ? head : body).append(tr);
        });

        table.append(head, body);
        wrapper.append(table);
        wrapper.addEventListener("mousedown", (event) => {
            event.preventDefault();
            const cell = event.target.closest("[data-offset]");
            const offset = cell ? Number(cell.dataset.offset) : 0;
            view.focus();
            view.dispatch({ selection: { anchor: view.posAtDOM(wrapper) + offset }, scrollIntoView: true });
        });
        return wrapper;
    }
    ignoreEvent() {
        return true;
    }
}
