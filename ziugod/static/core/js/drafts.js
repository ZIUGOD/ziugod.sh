// Drafts: what is typed in the note forms is kept in this browser until the
// server confirms it saved the note (a short-lived cookie set by the redirect).
// A draft found later is offered, never applied on its own. Logging out erases
// them all. Private notes get no draft: the server stores them encrypted, and
// the browser's storage would keep them readable. Nothing is sent anywhere.
(() => {
    "use strict";

    const source = document.getElementById("tool-settings");
    const settings = source ? JSON.parse(source.textContent) : null;
    if (!settings) {
        return;
    }
    const PREFIX = "ziugod.draft.";
    const FIELDS = ["title", "content", "is_private"];

    function storage() {
        try {
            return window.localStorage;
        } catch {
            return null;
        }
    }

    const store = storage();
    if (!store) {
        return;
    }
    const keyFor = (name) => `${PREFIX}${settings.user}.${name}`;

    function read(key) {
        try {
            return JSON.parse(store.getItem(key));
        } catch {
            return null;
        }
    }

    // Saved notes need no draft any more, and old drafts expire.
    function tidy() {
        const cookie = document.cookie.split("; ").find((pair) => pair.startsWith(`${settings.savedCookie}=`));
        if (cookie) {
            store.removeItem(keyFor(cookie.slice(settings.savedCookie.length + 1)));
            document.cookie = `${settings.savedCookie}=; Max-Age=0; path=/; SameSite=Lax`;
        }
        const oldest = Date.now() - settings.draftMaxAgeDays * 86400000;
        for (const key of Object.keys(store).filter((name) => name.startsWith(PREFIX))) {
            const draft = read(key);
            // Drafts of private notes kept by an earlier version go too.
            if (!(draft?.at >= oldest) || draft.values?.is_private === "on") {
                store.removeItem(key);
            }
        }
    }

    function forgetAll() {
        for (const key of Object.keys(store).filter((name) => name.startsWith(PREFIX))) {
            store.removeItem(key);
        }
    }

    function watch(form) {
        const key = keyFor(form.dataset.draft);
        const fields = FIELDS.map((name) => form.elements[name]).filter(Boolean);
        const valueOf = (field) => (field.type === "checkbox" ? (field.checked ? "on" : "") : field.value);
        const values = () => Object.fromEntries(fields.map((field) => [field.name, valueOf(field)]));
        const same = (a, b) => fields.every((field) => (a?.[field.name] ?? "") === (b?.[field.name] ?? ""));
        const blank = Object.fromEntries(fields.map((field) => [field.name, ""]));
        // A form sent back with errors shows text that was never saved, so
        // there is nothing saved to compare with.
        const rejected = form.dataset.draftRejected === "true";
        const base = rejected ? blank : values();
        let last = null;
        let waiting = null; // a draft offered and not yet answered
        const note = document.createElement("p");
        note.className = "draft-note small";
        note.setAttribute("role", "status");
        form.prepend(note);

        const time = (at) => new Date(at).toLocaleString();

        function save() {
            if (form.elements.is_private?.checked) {
                store.removeItem(key);
                waiting = null;
                last = null;
                note.classList.remove("is-offer");
                note.textContent = "private note: no draft is kept in this browser";
                return;
            }
            if (waiting) {
                return; // never overwrite a draft still being offered
            }
            const current = values();
            if (last && same(current, last)) {
                return;
            }
            last = current;
            try {
                if (same(current, base)) {
                    store.removeItem(key);
                    note.textContent = "";
                } else {
                    const at = Date.now();
                    store.setItem(key, JSON.stringify({ values: current, base, at }));
                    note.textContent = `draft kept in this browser · ${new Date(at).toLocaleTimeString()}`;
                }
            } catch {
                note.textContent = "draft not kept: the browser storage is full or blocked";
            }
        }

        function button(label, style, action) {
            const node = document.createElement("button");
            node.type = "button";
            node.className = `btn btn-sm ${style}`;
            node.textContent = label;
            node.addEventListener("click", action);
            return node;
        }

        function offer(draft) {
            waiting = draft;
            const changed = !rejected && !same(draft.base, base);
            const text = document.createElement("span");
            text.textContent =
                `unsaved draft from ${time(draft.at)}` +
                (changed ? " · the note was changed after it" : "") +
                " · autosave waits for your answer";
            const answer = () => {
                waiting = null;
                last = null;
                note.classList.remove("is-offer");
                note.textContent = "";
                save();
            };
            const restore = button("[↺] restore_draft", "btn-outline-warning", () => {
                for (const field of fields) {
                    if (field.type === "checkbox") {
                        field.checked = draft.values[field.name] === "on";
                        continue;
                    }
                    field.value = draft.values[field.name] ?? "";
                    // The live editor listens for this and shows the new text.
                    field.dispatchEvent(new CustomEvent("md-editor:set"));
                }
                answer();
            });
            const discard = button("[×] discard", "btn-outline-secondary", () => {
                store.removeItem(key);
                answer();
            });
            note.classList.add("is-offer");
            note.replaceChildren(text, restore, discard);
        }

        form.elements.is_private?.addEventListener("change", save);

        const draft = form.elements.is_private?.checked ? null : read(key);
        if (draft?.values && !same(draft.values, values())) {
            offer(draft);
        } else if (draft && !rejected) {
            store.removeItem(key);
        }

        save();
        window.setInterval(save, settings.draftSaveMs);
        form.addEventListener("submit", save);
        window.addEventListener("pagehide", save);
        document.addEventListener("visibilitychange", () => document.hidden && save());
    }

    tidy();
    document.addEventListener("DOMContentLoaded", () => {
        for (const form of document.querySelectorAll("form[data-clear-drafts]")) {
            form.addEventListener("submit", forgetAll);
        }
        if (settings.drafts) {
            document.querySelectorAll("form[data-draft]").forEach(watch);
        }
    });
})();
