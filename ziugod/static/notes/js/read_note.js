// Note page helpers, built from the text already on the page: a table of
// contents drawn like `tree`, and a reading progress bar.
(() => {
    "use strict";

    const source = document.getElementById("tool-settings");
    const settings = source ? JSON.parse(source.textContent) : null;
    const content = document.querySelector(".note-content");
    if (!settings || !content) {
        return;
    }

    function element(tag, className, text) {
        const node = document.createElement(tag);
        node.className = className;
        if (text) {
            node.textContent = text;
        }
        return node;
    }

    // ---- Table of contents -----------------------------------------------------

    // Headings become a tree: each one holds the deeper ones that follow it.
    function outline(headings) {
        const root = { level: 0, children: [] };
        const open = [root];
        for (const heading of headings) {
            const level = Number(heading.tagName[1]);
            while (open.at(-1).level >= level) {
                open.pop();
            }
            const entry = { level, heading, children: [] };
            open.at(-1).children.push(entry);
            open.push(entry);
        }
        return root.children;
    }

    function branch(entries, prefix) {
        const list = element("ul", "note-toc-list list-unstyled mb-0");
        entries.forEach((entry, index) => {
            const last = index === entries.length - 1;
            const item = element("li", "");
            const row = element("div", "note-toc-row");
            const lines = element("span", "note-toc-lines no-select", prefix + (last ? "└── " : "├── "));
            lines.setAttribute("aria-hidden", "true");
            const link = element("a", "note-toc-link", entry.heading.textContent.trim());
            link.href = `#${entry.heading.id}`;
            row.append(lines, link);
            item.append(row);
            if (entry.children.length) {
                item.append(branch(entry.children, prefix + (last ? "    " : "│   ")));
            }
            list.append(item);
        });
        return list;
    }

    function tableOfContents() {
        // Footnotes and the like have no id of their own: only real headings.
        const headings = [...content.querySelectorAll(":is(h2, h3, h4, h5, h6)[id]")];
        if (headings.length < settings.tocMinHeadings) {
            return;
        }
        const box = element("details", "note-toc small");
        box.open = true;
        const summary = element("summary", "note-toc-summary", `$ tree --headings (${headings.length})`);
        const nav = element("nav", "");
        nav.setAttribute("aria-label", "Table of contents");
        nav.append(branch(outline(headings), ""));
        box.append(summary, nav);
        content.before(box);
    }

    // ---- Reading progress ------------------------------------------------------

    function readingBar() {
        const words = content.textContent.split(/\s+/).filter((word) => /[\p{L}\p{N}]/u.test(word)).length;
        const minutes = words / settings.wordsPerMinute;
        const stats = document.querySelector(".note-stats");
        if (stats && words) {
            stats.append(element("li", "", `~${Math.max(1, Math.round(minutes))} min read`));
        }

        // Decoration for the eyes: screen readers have their own sense of place.
        const bar = element("div", "reading-bar font-monospace no-select");
        bar.setAttribute("aria-hidden", "true");
        bar.hidden = true;
        document.body.append(bar);
        let queued = false;

        function draw() {
            queued = false;
            // 100% when the end of the note comes into view.
            const end = content.getBoundingClientRect().bottom + window.scrollY - window.innerHeight;
            const done = end > 0 ? Math.min(Math.max(window.scrollY / end, 0), 1) : 1;
            bar.hidden = end <= 0 || window.scrollY < 40;
            if (bar.hidden) {
                return;
            }
            const full = Math.round(done * settings.barCells);
            const left = Math.ceil(minutes * (1 - done));
            bar.textContent =
                `[${"#".repeat(full)}${"-".repeat(settings.barCells - full)}] ${Math.round(done * 100)}%` +
                (done < 1 ? ` · ~${Math.max(1, left)} min left` : " · EOF");
        }

        const schedule = () => {
            if (!queued) {
                queued = true;
                window.requestAnimationFrame(draw);
            }
        };
        window.addEventListener("scroll", schedule, { passive: true });
        window.addEventListener("resize", schedule);
        // Pictures, math and folded callouts change the height.
        new ResizeObserver(schedule).observe(content);
        draw();
    }

    if (settings.toc) {
        tableOfContents();
    }
    if (settings.readingBar) {
        readingBar();
    }
})();
