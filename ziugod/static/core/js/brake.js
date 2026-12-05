// A brake on repeated requests, in the visitor's browser: the same link or form
// is not sent twice in a row, and a burst of clicks and submits has to wait.
// It spares the server from impatience, not from abuse: a script, a bot or the
// reload key goes around it. Those limits live in front of the server.
(() => {
    "use strict";

    const source = document.getElementById("tool-settings");
    const settings = source ? JSON.parse(source.textContent) : null;
    if (!settings?.brake) {
        return;
    }
    const { repeatMs, maxActions, windowMs, formWaitMs } = settings.brake;
    const KEY = "ziugod.brake";

    let times = []; // used as is when the storage is blocked
    let sent = new WeakMap(); // form -> when it was sent
    let lastLink = { href: "", at: 0 };
    let notice = null;
    let timer = 0;

    function recent(now) {
        try {
            times = JSON.parse(window.sessionStorage.getItem(KEY)) ?? times;
        } catch {
            // Keep what this page counted.
        }
        return times.filter((at) => now - at < windowMs);
    }

    function count(now) {
        times = [...recent(now), now];
        try {
            window.sessionStorage.setItem(KEY, JSON.stringify(times));
        } catch {
            // Counted for this page only.
        }
    }

    // Milliseconds until another action fits in the window.
    function wait(now) {
        const inside = recent(now);
        return inside.length < maxActions ? 0 : inside[inside.length - maxActions] + windowMs - now;
    }

    function say(milliseconds) {
        if (!notice) {
            notice = document.createElement("div");
            notice.className = "brake-note font-monospace small";
            notice.setAttribute("role", "status");
            document.body.append(notice);
        }
        let left = Math.ceil(milliseconds / 1000);
        const show = () => {
            notice.hidden = left <= 0;
            notice.textContent = `$ sleep ${left} # too many requests`;
            if (left-- <= 0) {
                window.clearInterval(timer);
            }
        };
        window.clearInterval(timer);
        timer = window.setInterval(show, 1000);
        show();
    }

    // True, and counted, when one more request may go; otherwise says how long.
    function allow() {
        const now = Date.now();
        const milliseconds = wait(now);
        if (milliseconds > 0) {
            say(milliseconds);
            return false;
        }
        count(now);
        return true;
    }

    window.requestBrake = { allow };

    window.addEventListener("click", (event) => {
        if (event.defaultPrevented || event.button !== 0) {
            return;
        }
        // Opening in another tab or window is the browser's business.
        if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) {
            return;
        }
        const link = event.target.closest?.("a[href]");
        if (!link || (link.target && link.target !== "_self") || link.hasAttribute("download")) {
            return;
        }
        const url = new URL(link.href);
        const samePage = url.pathname === location.pathname && url.search === location.search;
        if (url.origin !== location.origin || (samePage && url.hash)) {
            return; // another site, or moving within this page: no request here
        }
        const now = Date.now();
        if (link.href === lastLink.href && now - lastLink.at < repeatMs) {
            event.preventDefault();
        } else if (allow()) {
            lastLink = { href: link.href, at: now };
        } else {
            event.preventDefault();
        }
    });

    // Caught on the way down, so a held submit reaches no other listener.
    window.addEventListener(
        "submit",
        (event) => {
            const form = event.target;
            if (form.method === "dialog") {
                return;
            }
            const now = Date.now();
            const pending = now - (sent.get(form) ?? -Infinity) < formWaitMs;
            const milliseconds = wait(now);
            if (pending || milliseconds > 0) {
                event.preventDefault();
                event.stopImmediatePropagation();
                if (!pending) {
                    say(milliseconds);
                }
                return;
            }
            // Counted once the other listeners had their say (a missing field).
            window.setTimeout(() => {
                if (!event.defaultPrevented) {
                    count(now);
                    sent.set(form, now);
                    form.setAttribute("aria-busy", "true");
                    window.setTimeout(() => form.removeAttribute("aria-busy"), formWaitMs);
                }
            });
        },
        true,
    );

    // Back from the history cache: the forms may be sent again.
    window.addEventListener("pageshow", (event) => {
        if (event.persisted) {
            sent = new WeakMap();
            lastLink = { href: "", at: 0 };
            document.querySelectorAll("form[aria-busy]").forEach((form) => form.removeAttribute("aria-busy"));
        }
    });
})();
