// A field with a maximum takes nothing past it, and silently: this says so, which
// matters most for a pasted password. The Markdown editor reports it by itself.
(() => {
    "use strict";

    const notes = new WeakMap();

    function noteFor(field) {
        let note = notes.get(field);
        if (!note) {
            note = document.createElement("p");
            note.className = "limit-note small text-warning";
            note.setAttribute("role", "status");
            field.insertAdjacentElement("afterend", note);
            notes.set(field, note);
        }
        return note;
    }

    document.addEventListener("input", (event) => {
        const field = event.target;
        if (!field.matches?.("input[maxlength], textarea[maxlength]")) {
            return;
        }
        const full = field.value.length >= field.maxLength;
        if (full || notes.has(field)) {
            noteFor(field).textContent = full
                ? `limit of ${field.maxLength} characters reached: nothing past it is taken`
                : "";
        }
    });
})();
