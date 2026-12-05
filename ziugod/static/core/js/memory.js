// The notes this browser has seen, read from the pages it has shown and kept in
// localStorage, with the public tags found on them. The command palette searches them and the effects talk about
// them. Nothing is asked from the server. Private notes are never kept: another
// person using this browser must not find them.
(() => {
    "use strict";

    const SEEN = "ziugod.effects.seen";
    const source = document.getElementById("tool-settings");
    if (!source) {
        return;
    }
    const settings = JSON.parse(source.textContent);

    function read() {
        try {
            return JSON.parse(window.localStorage.getItem(SEEN));
        } catch {
            return null; // unreadable or blocked: start over
        }
    }

    const noteId = (path) => Number(path?.match(/\d+/)?.[0]);
    const textOf = (element) => element?.textContent.trim();
    // Creation time, from the <time> the page shows. Ids need not follow it
    // (imported or seeded notes), so the dates decide what is newer.
    const createdIn = (element) => Date.parse(element?.querySelector("time")?.dateTime) || 0;

    // Tag names written in the elements found, without the "#".
    const tagsIn = (selector) => [
        ...new Set([...document.querySelectorAll(selector)].map((tag) => textOf(tag).slice(1).toLowerCase())),
    ];

    // Notes in the list on this page (home or a profile).
    function listed(known) {
        const profile = location.pathname.match(/^\/u\/([^/]+)/);
        return [...document.querySelectorAll(".note-entry:not([data-private])")].flatMap((entry) => {
            const id = noteId(entry.querySelector(".note-link")?.pathname);
            const title = textOf(entry.querySelector(".note-title"));
            const author =
                textOf(entry.querySelector(".note-author")) ??
                (profile ? decodeURIComponent(profile[1]) : known.get(id)?.author);
            return id && title ? [{ id, title, author: author ?? "", created: createdIn(entry) }] : [];
        });
    }

    // The note being read.
    function opened() {
        const title = textOf(document.querySelector("#note-title .md-inline"));
        if (!title || document.querySelector(".note-header[data-private]")) {
            return [];
        }
        const author = textOf(document.querySelector(".note-byline")) ?? "";
        const created = createdIn(document.querySelector(".note-header"));
        const tags = tagsIn(".note-content a.md-tag");
        return [{ id: noteId(location.pathname), title, author, created, tags }];
    }

    // "fresh" are the notes the home page shows for the first time.
    function remember() {
        const saved = read();
        const known = new Map((saved?.notes ?? []).map((note) => [note.id, note]));
        const heading = document.querySelector("[data-fx-total]");
        const home = heading?.dataset.fxPage === "1";
        const shown = listed(known);
        const total = heading ? Number(heading.dataset.fxTotal) : (saved?.total ?? null);
        const fresh = home && saved?.latest !== undefined ? shown.filter((note) => note.created > saved.latest) : [];
        if (home) {
            // Forget deleted notes: missing from the page that should list them.
            const present = new Set(shown.map((note) => note.id));
            const complete = document.querySelectorAll(".note-entry").length >= total;
            const oldest = Math.min(...shown.map((note) => note.created));
            for (const [id, note] of known) {
                // Same minute as the oldest one shown: it may be on page 2.
                if ((complete || note.created > oldest) && !present.has(id)) {
                    known.delete(id);
                }
            }
        }
        // A note made private since it was seen is forgotten.
        for (const hidden of document.querySelectorAll(".note-entry[data-private] .note-link")) {
            known.delete(noteId(hidden.pathname));
        }
        if (document.querySelector(".note-header[data-private]")) {
            known.delete(noteId(location.pathname));
        }
        const current = opened();
        // A list does not show tags: those seen on the note's own page stay.
        for (const note of [...shown, ...current]) {
            known.set(note.id, { ...known.get(note.id), ...note });
        }
        // The newest notes, and always the one being read.
        const kept = new Set(current.map((note) => note.id));
        const newestFirst = (a, b) => (b.created ?? 0) - (a.created ?? 0) || b.id - a.id;
        const notes = [...known.values()]
            .sort((a, b) => kept.has(b.id) - kept.has(a.id) || newestFirst(a, b))
            .slice(0, settings.seenNotes)
            .sort(newestFirst);
        const latest = home ? Math.max(saved?.latest ?? 0, ...shown.map((note) => note.created)) : saved?.latest;
        const at = heading ? Date.now() : saved?.at;
        // Of the cloud on the home page, only the tags public notes hold.
        const cloud = document.querySelector(".tag-cloud")
            ? tagsIn("[data-public-tag]")
            : (saved?.cloud ?? []);
        try {
            window.localStorage.setItem(SEEN, JSON.stringify({ notes, total, latest, at, cloud }));
        } catch {
            // Not remembered; this page still knows them.
        }
        const tags = [...new Set([...cloud, ...notes.flatMap((note) => note.tags ?? [])])].sort();
        return { notes, total, at, fresh, tags };
    }

    window.noteMemory = remember();
})();
