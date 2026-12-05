// Command palette: ctrl+k (⌘k on a Mac) or the footer button. It offers the
// commands of this page, the sections of the open note, and the notes and tags
// this browser has seen (memory.js). Everything is searched here, in the browser.
(() => {
    "use strict";

    const source = document.getElementById("tool-settings");
    const settings = source ? JSON.parse(source.textContent) : null;
    if (!settings?.palette) {
        return;
    }

    // "Edição" is found by "edicao".
    const folded = (text) => text.normalize("NFD").replace(/\p{Diacritic}/gu, "").toLowerCase();

    // Held back, like a clicked link, after a burst of requests (brake.js).
    const go = (url) => () => (window.requestBrake?.allow() ?? true) && window.location.assign(url);

    function commands() {
        const list = [{ label: "cd ~/notes", hint: "home", run: go(settings.urls.home) }];
        if (settings.user) {
            list.push(
                { label: "nano new_note.txt", hint: "new note", run: go(settings.urls.create) },
                { label: `finger ${settings.user}`, hint: "my profile", run: go(settings.urls.profile) },
                { label: "status --set", hint: "my status", run: go(settings.urls.status) },
            );
        } else {
            list.push({ label: "authenticate", hint: "sign in", run: go(settings.urls.login) });
        }
        // What this page itself offers: edit and delete on your own note.
        for (const link of document.querySelectorAll('[aria-label="Note actions"] a')) {
            list.push({ label: link.textContent.trim(), hint: "this note", run: go(link.href) });
        }
        list.push({ label: "git remote", hint: "source code", run: go(settings.urls.source) });
        return list;
    }

    function sections() {
        return [...document.querySelectorAll(".note-content :is(h2, h3, h4, h5, h6)[id]")].map((heading) => ({
            label: `## ${heading.textContent.trim()}`,
            hint: "section",
            run: () => {
                window.location.hash = heading.id;
                heading.scrollIntoView();
            },
        }));
    }

    function notes() {
        return (window.noteMemory?.notes ?? []).map((note) => ({
            label: note.title,
            hint: note.author ? `note · ${note.author}` : "note",
            run: go(settings.urls.note.replace("/0/", `/${note.id}/`)),
        }));
    }

    // A name the tag pages accept (see core/markdown/tags.py).
    const TAG_NAME = /^(?=.*\p{L})[\p{L}\p{N}_\u0300-\u036f-]+(?:\/[\p{L}\p{N}_\u0300-\u036f-]+)*$/u;

    function tagEntry(name, label, hint) {
        const path = name.split("/").map(encodeURIComponent).join("/");
        return { label, hint, run: go(settings.urls.tag.replace("/0/", `/${path}/`)) };
    }

    // The tags on this page and those the browser remembers.
    function tags() {
        if (!settings.urls.tag) {
            return []; // visitors have no tags to search
        }
        const here = [...document.querySelectorAll("a.md-tag, a.tag-chip")].map((tag) =>
            tag.textContent.trim().slice(1).toLowerCase(),
        );
        return [...new Set([...here, ...(window.noteMemory?.tags ?? [])])]
            .sort()
            .map((name) => tagEntry(name, `#${name}`, "tag"));
    }

    function element(tag, className, text) {
        const node = document.createElement(tag);
        node.className = className;
        if (text) {
            node.textContent = text;
        }
        return node;
    }

    let dialog = null;
    let input = null;
    let results = null;
    let entries = [];
    let matches = [];
    let active = 0;

    function select(index) {
        active = matches.length ? (index + matches.length) % matches.length : 0;
        [...results.children].forEach((item, position) => {
            item.setAttribute("aria-selected", String(position === active));
        });
        const item = matches.length ? results.children[active] : null;
        item?.scrollIntoView({ block: "nearest" });
        if (item) {
            input.setAttribute("aria-activedescendant", item.id);
        } else {
            input.removeAttribute("aria-activedescendant");
        }
    }

    function run(entry) {
        dialog.close();
        entry?.run();
    }

    function search() {
        const terms = folded(input.value).split(/\s+/).filter(Boolean);
        matches = entries
            .filter((entry) => {
                const text = folded(`${entry.label} ${entry.hint}`);
                return terms.every((term) => text.includes(term));
            })
            .slice(0, settings.maxResults);
        // "#name" can be searched even when this browser has never seen it.
        const typed = input.value.trim().toLowerCase();
        const name = typed.slice(1);
        if (settings.urls.tag && typed.startsWith("#") && TAG_NAME.test(name) && !matches.some((entry) => entry.label === typed)) {
            matches.push(tagEntry(name, `grep ${typed}`, "search tag"));
        }
        results.replaceChildren(
            ...matches.map((entry, index) => {
                const item = element("li", "palette-item");
                item.id = `palette-item-${index}`;
                item.setAttribute("role", "option");
                item.append(element("span", "palette-label", entry.label), element("span", "palette-hint", entry.hint));
                item.addEventListener("click", () => run(entry));
                item.addEventListener("pointermove", () => active !== index && select(index));
                return item;
            }),
        );
        if (!matches.length) {
            const empty = element("li", "palette-empty", "command not found");
            empty.setAttribute("role", "presentation");
            results.append(empty);
        }
        select(0);
    }

    function build() {
        dialog = element("dialog", "palette font-monospace");
        dialog.setAttribute("aria-label", "Command palette");
        input = element("input", "palette-input");
        Object.assign(input, { type: "text", maxLength: 100, autocomplete: "off", spellcheck: false, placeholder: "type a command, a note or a #tag" });
        input.setAttribute("role", "combobox");
        input.setAttribute("aria-label", "Search commands, notes and tags");
        input.setAttribute("aria-controls", "palette-results");
        input.setAttribute("aria-expanded", "true");
        results = element("ul", "palette-results");
        results.id = "palette-results";
        results.setAttribute("role", "listbox");
        results.setAttribute("aria-label", "Results");
        const note = element("p", "palette-note", "↑↓ choose · enter run · esc close · notes: the ones this browser has seen");
        dialog.append(input, results, note);
        document.body.append(dialog);

        input.addEventListener("input", search);
        input.addEventListener("keydown", (event) => {
            if (event.key === "ArrowDown" || event.key === "ArrowUp") {
                event.preventDefault();
                select(active + (event.key === "ArrowDown" ? 1 : -1));
            } else if (event.key === "Enter" && !event.isComposing) {
                event.preventDefault();
                run(matches[active]);
            }
        });
        // A click on the backdrop closes it.
        dialog.addEventListener("click", (event) => {
            if (event.target === dialog) {
                dialog.close();
            }
        });
    }

    function open() {
        if (!dialog) {
            build();
        }
        if (dialog.open) {
            return;
        }
        entries = [...commands(), ...sections(), ...notes(), ...tags()];
        input.value = "";
        dialog.showModal();
        search();
        input.focus();
    }

    window.addEventListener("keydown", (event) => {
        // The editor uses ctrl+k for links: whatever it handled stays its own.
        if (event.defaultPrevented || event.altKey || event.shiftKey || !(event.ctrlKey || event.metaKey)) {
            return;
        }
        if (event.key.toLowerCase() === "k") {
            event.preventDefault();
            if (dialog?.open) {
                dialog.close();
            } else {
                open();
            }
        }
    });

    document.addEventListener("DOMContentLoaded", () => {
        const button = document.querySelector("[data-palette-open]");
        if (button) {
            button.hidden = false;
            button.addEventListener("click", open);
        }
    });
})();
