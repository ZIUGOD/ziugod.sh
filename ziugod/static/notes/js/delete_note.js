document.addEventListener("DOMContentLoaded", () => {
    const buttonDeleteNote = document.getElementById("confirm-delete");

    if (!buttonDeleteNote) { return; }

    // Delay is configured via DELETE_CONFIRM_DELAY_MS in core/config.py.
    const delayMs = Number.parseInt(buttonDeleteNote.dataset.delayMs, 10);

    if (!(delayMs > 0)) { return; }

    buttonDeleteNote.disabled = true;

    setTimeout(() => {
        buttonDeleteNote.disabled = false;
    }, delayMs);
});
