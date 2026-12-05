// "Living terminal" effects: small things that move by themselves. Everything
// happens in the visitor's browser, from what the pages already carry: nothing
// here sends a request to the server.
//
// What exists and every number come from core/config.py, through the
// #fx-settings JSON of base.html. Each effect has start() and stop(); apply()
// decides which ones run. An effect runs when the server offers it, the visitor
// has not turned it off, and the page has no editor. A system asking for less
// motion starts them all off. Looping effects rest while the tab is hidden.
//
// Plain script on purpose: no build step. It is loaded in <head>, not deferred,
// so the boot effect can hide the list before the first paint.
(() => {
    "use strict";

    const source = document.getElementById("fx-settings");
    if (!source) {
        return;
    }
    const settings = JSON.parse(source.textContent);
    const root = document.documentElement;
    const PREFERENCES = "ziugod.effects";
    const BOOTED = "ziugod.effects.booted";
    const lessMotion = window.matchMedia("(prefers-reduced-motion: reduce)");

    // Storage may be blocked (private mode): the effects still work.
    const store = {
        get(area, key) {
            try {
                return window[area].getItem(key);
            } catch {
                return null;
            }
        },
        set(area, key, value) {
            try {
                if (value === null) {
                    window[area].removeItem(key);
                } else {
                    window[area].setItem(key, value);
                }
            } catch {
                // The choice just is not remembered.
            }
        },
    };

    function readPreferences() {
        try {
            const value = JSON.parse(store.get("localStorage", PREFERENCES));
            return value && typeof value === "object" ? value : {};
        } catch {
            return {};
        }
    }

    let preferences = readPreferences();
    let quiet = false; // true on pages with an editor
    const offered = (name) => settings.effects.includes(name);
    const wanted = (name) => offered(name) && (preferences[name] ?? !lessMotion.matches);

    const between = (low, high) => low + Math.random() * (high - low);
    const oneOf = (list) => list[Math.floor(Math.random() * list.length)];
    const counted = (count, noun) => `${count} ${noun}${count === 1 ? "" : "s"}`;

    // A cancellable chain of timeouts. wait() never resolves once stopped, and
    // holds on while the tab is hidden.
    function timeline() {
        let alive = true;
        let timer = 0;
        const wait = (ms) =>
            new Promise((resolve) => {
                const tick = (delay) => {
                    timer = window.setTimeout(() => {
                        if (!alive) {
                            return;
                        }
                        if (document.hidden) {
                            tick(500);
                        } else {
                            resolve();
                        }
                    }, delay);
                };
                if (alive) {
                    tick(ms);
                }
            });
        return {
            wait,
            get alive() {
                return alive;
            },
            stop() {
                alive = false;
                window.clearTimeout(timer);
            },
        };
    }

    // ---- What the browser knows ------------------------------------------------

    const SEEN = "ziugod.effects.seen";

    // How long this page really took to arrive (Navigation Timing).
    function pageTime() {
        const [timing] = performance.getEntriesByType("navigation");
        return timing ? Math.max(1, Math.round(timing.responseEnd - timing.requestStart)) : null;
    }

    // Reads the notes listed on this page and remembers them in this browser.
    // "fresh" are the ones the home page shows for the first time.
    function remembered() {
        let saved = null;
        try {
            saved = JSON.parse(store.get("localStorage", SEEN));
        } catch {
            // Unreadable: start over.
        }
        const known = new Map((saved?.notes ?? []).map((note) => [note.id, note]));
        const heading = document.querySelector("[data-fx-total]");
        const home = heading?.dataset.fxPage === "1";
        const profile = location.pathname.match(/^\/u\/([^/]+)/);
        const shown = [...document.querySelectorAll(".note-entry")].flatMap((entry) => {
            const id = Number(entry.querySelector(".note-link")?.pathname.match(/\d+/)?.[0]);
            const title = entry.querySelector(".note-title")?.textContent.trim();
            const author =
                entry.querySelector(".note-author")?.textContent.trim() ??
                (profile ? decodeURIComponent(profile[1]) : "");
            return id && title ? [{ id, title, author }] : [];
        });
        const total = heading ? Number(heading.dataset.fxTotal) : (saved?.total ?? null);
        const fresh = home && saved?.newest !== undefined ? shown.filter((note) => note.id > saved.newest) : [];
        if (home) {
            // Forget deleted notes: missing from the page that should list them.
            const present = new Set(shown.map((note) => note.id));
            const lowest = shown.length >= total ? 0 : Math.min(...shown.map((note) => note.id));
            for (const id of known.keys()) {
                if (id >= lowest && !present.has(id)) {
                    known.delete(id);
                }
            }
        }
        for (const note of shown) {
            known.set(note.id, note);
        }
        const notes = [...known.values()].sort((a, b) => b.id - a.id).slice(0, settings.seenNotes);
        const newest = home ? Math.max(saved?.newest ?? 0, ...shown.map((note) => note.id)) : saved?.newest;
        const at = heading ? Date.now() : saved?.at;
        store.set("localStorage", SEEN, JSON.stringify({ notes, total, newest, at }));
        return { notes, total, at, fresh };
    }

    let memory = { notes: [], total: null, fresh: [] };

    // The visitor's own connection, as the browser reports it.
    const network = {
        listeners: new Set(),
        subscribe(listener) {
            this.listeners.add(listener);
            listener(navigator.onLine, false);
            return () => this.listeners.delete(listener);
        },
        changed() {
            for (const listener of this.listeners) {
                listener(navigator.onLine, true);
            }
        },
    };
    window.addEventListener("online", () => network.changed());
    window.addEventListener("offline", () => network.changed());

    // ---- Service status (footer) -----------------------------------------------

    // "online" is what the server wrote: it had just served the page.
    function statusBoard() {
        const text = document.querySelector("[data-fx-status]");
        const detail = document.querySelector("[data-fx-latency]");
        if (!text || !detail) {
            return;
        }
        const served = text.textContent;
        network.subscribe((up) => {
            const word = up ? served : "no network";
            if (text.textContent !== word) {
                text.textContent = word;
            }
            const took = pageTime();
            detail.textContent = up && took ? `· page in ${took} ms` : "";
            if (up) {
                delete root.dataset.fxHealth;
            } else {
                root.dataset.fxHealth = "down";
            }
        });
    }

    // ---- Idle terminal ---------------------------------------------------------

    function formatDuration(seconds) {
        const days = Math.floor(seconds / 86400);
        const hours = Math.floor((seconds % 86400) / 3600);
        const minutes = Math.floor((seconds % 3600) / 60);
        if (days) {
            return `${days}d ${hours}h ${minutes}m`;
        }
        if (hours) {
            return `${hours}h ${minutes}m`;
        }
        return minutes ? `${minutes}m ${seconds % 60}s` : `${seconds}s`;
    }

    let lastPhrase = "";
    function fortune() {
        const others = settings.phrases.filter((phrase) => phrase !== lastPhrase);
        lastPhrase = oneOf(others.length ? others : settings.phrases) ?? "";
        return `"${lastPhrase}"`;
    }

    const quoted = (note) => `«${note.title}»${note.author ? ` by ${note.author}` : ""}`;
    const UNSEEN = "not seen yet: open the home page";

    function commands() {
        const list = [
            ["uptime", () => `this page open for ${formatDuration(Math.floor(performance.now() / 1000))}`],
            [
                "ls ~/notes | wc -l",
                () =>
                    memory.total === null ? UNSEEN : `${memory.total}, as of ${new Date(memory.at).toLocaleTimeString()}`,
            ],
            ["ls -t ~/notes | head -1", () => (memory.notes[0] ? quoted(memory.notes[0]) : UNSEEN)],
            ["time curl .", () => `this page arrived in ${pageTime() ?? "?"} ms`],
            ["date", () => new Date().toString().replace(/ \(.*\)$/, "")],
            ["whoami", () => settings.user],
        ];
        if (settings.phrases.length) {
            // Twice: the fortunes are the fun part.
            list.splice(2, 0, ["fortune", fortune]);
            list.push(["fortune", fortune]);
        }
        return list;
    }

    function idleTerminal() {
        let run = null;
        let unsubscribe = null;
        return {
            start() {
                const box = document.querySelector("[data-fx-idle]");
                if (!box) {
                    return;
                }
                const command = box.querySelector(".fx-idle-command");
                const output = box.querySelector(".fx-idle-output");
                const list = commands();
                // Waiting to be typed; they go first.
                const news = memory.fresh
                    .slice(0, 3)
                    .map((note) => ["tail -f ~/notes", () => `new since your last visit: ${quoted(note)}`]);
                let next = 0;
                const clear = () => {
                    command.textContent = "";
                    output.textContent = "";
                };

                function type(delay) {
                    run?.stop();
                    const current = (run = timeline());
                    clear();
                    (async () => {
                        await current.wait(delay);
                        while (current.alive) {
                            const [text, answer] = news.shift() ?? list[next++ % list.length];
                            for (const char of text) {
                                command.textContent += char;
                                await current.wait(settings.typingMs * between(0.6, 1.5));
                            }
                            await current.wait(350);
                            output.textContent = answer();
                            await current.wait(settings.pauseMs);
                            clear();
                            await current.wait(800);
                        }
                    })();
                }

                box.hidden = false;
                type(1200);
                unsubscribe = network.subscribe((up, changed) => {
                    if (changed) {
                        news.push(["ip link", () => `network: ${up ? "up" : "down"}`]);
                        type(150);
                    }
                });
            },
            stop() {
                unsubscribe?.();
                unsubscribe = null;
                run?.stop();
                const box = document.querySelector("[data-fx-idle]");
                if (box) {
                    box.hidden = true;
                }
            },
        };
    }

    // ---- Heartbeat -------------------------------------------------------------

    // Pure CSS. "off" also stills the soft pulse the dot has without effects.
    function heartbeat() {
        return {
            start() {
                root.classList.remove("fx-pulse-off");
                root.classList.add("fx-pulse");
            },
            stop() {
                root.classList.remove("fx-pulse");
                root.classList.add("fx-pulse-off");
            },
        };
    }

    // ---- Avatar ----------------------------------------------------------------

    // Floats while the browser is connected, goes gray and still when it is not,
    // and the signal breaks up on news.
    function avatar() {
        let unsubscribe = null;
        let timer = 0;
        const link = () => document.querySelector(".avatar-link");
        function glitch() {
            window.clearTimeout(timer);
            link()?.classList.add("fx-glitch");
            timer = window.setTimeout(() => link()?.classList.remove("fx-glitch"), 550);
        }
        return {
            start() {
                root.classList.add("fx-avatar");
                unsubscribe = network.subscribe((up, changed) => {
                    root.classList.toggle("fx-avatar-down", !up);
                    if (changed) {
                        glitch();
                    }
                });
                if (memory.fresh.length) {
                    timer = window.setTimeout(glitch, 600);
                }
            },
            stop() {
                unsubscribe?.();
                unsubscribe = null;
                window.clearTimeout(timer);
                root.classList.remove("fx-avatar", "fx-avatar-down");
                link()?.classList.remove("fx-glitch");
            },
        };
    }

    // ---- Boot ------------------------------------------------------------------

    const MARKS = { ok: "[ ok ]" };

    function boot() {
        let finish = null;
        let log = null;

        const clearLog = () => {
            log?.remove();
            log = null;
        };

        function say(kind, text) {
            const line = document.createElement("div");
            const mark = document.createElement("span");
            mark.className = `fx-boot-${kind}`;
            mark.textContent = MARKS[kind];
            line.append(mark, ` ${text}`);
            log?.append(line);
        }

        function play() {
            const typed = document.querySelector("[data-fx-type]");
            if (!typed || finish) {
                root.classList.remove("fx-boot-pending");
                return;
            }
            store.set("sessionStorage", BOOTED, "true");
            const lines = [...document.querySelectorAll(".profile-row, .note-entry, .notes-empty")];
            const listed = lines.filter((line) => line.matches(".note-entry")).length;
            const text = typed.textContent;
            const run = timeline();
            // Long lists still finish quickly.
            const step = Math.min(settings.bootLineMs, 1600 / Math.max(lines.length, 1));

            clearLog();
            log = document.createElement("div");
            log.className = "fx-boot-log";
            log.setAttribute("aria-hidden", "true");
            typed.closest(".term-heading")?.append(log);

            root.classList.add("fx-boot-pending");
            lines.forEach((line) => line.classList.remove("fx-shown"));
            typed.textContent = "";
            typed.classList.add("fx-shown", "fx-typing");

            // Anyone in a hurry skips it with a key or a click.
            const skip = () => {
                finish?.();
                clearLog();
            };
            finish = () => {
                run.stop();
                typed.textContent = text;
                typed.classList.remove("fx-shown", "fx-typing");
                root.classList.remove("fx-boot-pending");
                lines.forEach((line) => line.classList.remove("fx-shown"));
                window.removeEventListener("keydown", skip);
                window.removeEventListener("pointerdown", skip);
                finish = null;
            };
            window.addEventListener("keydown", skip);
            window.addEventListener("pointerdown", skip);

            (async () => {
                await run.wait(250);
                for (const char of text) {
                    typed.textContent += char;
                    await run.wait(settings.bootTypingMs);
                }
                await run.wait(200);
                const took = pageTime();
                if (took) {
                    say("ok", `page received in ${took} ms`);
                }
                await run.wait(settings.bootLineMs * 2);
                for (const line of lines) {
                    line.classList.add("fx-shown");
                    await run.wait(step);
                }
                say("ok", `${counted(listed, "note")} listed`);
                await run.wait(250);
                finish?.();
            })();
        }

        return {
            start() {
                if (store.get("sessionStorage", BOOTED)) {
                    root.classList.remove("fx-boot-pending");
                } else {
                    play();
                }
            },
            stop() {
                finish?.();
                clearLog();
                root.classList.remove("fx-boot-pending");
            },
            play,
        };
    }

    // ---- Rain ------------------------------------------------------------------

    // Each falling column spells the title of a note this browser has seen. New
    // ones pour down in several columns; losing the network turns it red.
    function rain() {
        let canvas = null;
        let timer = 0;
        let unsubscribe = null;
        let columns = [];
        let titles = [];
        let down = false;
        const size = settings.rainFontPx;
        const glyphs = [...settings.rainGlyphs];

        const drop = (row, title = oneOf(titles), bright = false) => ({
            row,
            text: title ? [...`${title}   `] : [], // empty: random glyphs
            bright,
        });

        function resize() {
            const ratio = Math.min(window.devicePixelRatio || 1, 1.5);
            const width = window.innerWidth;
            const height = window.innerHeight;
            canvas.width = Math.round(width * ratio);
            canvas.height = Math.round(height * ratio);
            canvas.getContext("2d").setTransform(ratio, 0, 0, ratio, 0, 0);
            const rows = height / size;
            // Start spread over the screen and above it, so it never falls as one wave.
            columns = Array.from({ length: Math.ceil(width / size) }, () => drop(Math.floor(between(-rows, rows))));
        }

        function pour(title) {
            for (let count = Math.ceil(columns.length / 6); count > 0; count -= 1) {
                columns[Math.floor(Math.random() * columns.length)] = drop(Math.floor(between(-8, 0)), title, true);
            }
        }

        function hear(up) {
            down = !up;
        }

        function draw() {
            if (document.hidden) {
                return;
            }
            const context = canvas.getContext("2d");
            const style = getComputedStyle(root);
            const token = (name) => style.getPropertyValue(name).trim();
            const height = window.innerHeight;

            // Fade what is there towards transparent: that leaves the trails.
            context.globalCompositeOperation = "destination-out";
            context.fillStyle = `rgba(${token("--terminal-black-rgb")}, 0.12)`;
            context.fillRect(0, 0, window.innerWidth, height);
            context.globalCompositeOperation = "source-over";
            context.font = `${size}px monospace`;

            columns.forEach((column, index) => {
                const { row, text, bright } = column;
                if (row >= 0) {
                    const glyph = text.length ? text[row % text.length] : (oneOf(glyphs) ?? "");
                    let color = "--terminal-green";
                    if (down) {
                        color = "--terminal-red";
                    } else if (bright) {
                        color = "--terminal-text";
                    } else if (Math.random() < 0.04) {
                        color = "--terminal-purple-soft";
                    }
                    context.fillStyle = token(color);
                    context.fillText(glyph, index * size, row * size);
                }
                column.row += 1;
                if (row * size > height && Math.random() < 0.04) {
                    columns[index] = drop(Math.floor(between(-20, 0)));
                }
            });
        }

        return {
            start() {
                canvas = document.createElement("canvas");
                canvas.className = "fx-rain";
                canvas.setAttribute("aria-hidden", "true");
                canvas.style.opacity = String(settings.rainOpacity);
                document.body.prepend(canvas);
                titles = memory.notes.map((note) => note.title);
                resize();
                memory.fresh.forEach((note) => pour(note.title));
                window.addEventListener("resize", resize);
                timer = window.setInterval(draw, 1000 / settings.rainFps);
                unsubscribe = network.subscribe(hear);
            },
            stop() {
                unsubscribe?.();
                unsubscribe = null;
                window.clearInterval(timer);
                window.removeEventListener("resize", resize);
                canvas?.remove();
                canvas = null;
            },
        };
    }

    // ---- Switching -------------------------------------------------------------

    const effects = {
        idle: idleTerminal(),
        pulse: heartbeat(),
        avatar: avatar(),
        boot: boot(),
        rain: rain(),
    };
    const running = {};

    function apply() {
        for (const name of settings.effects) {
            const on = wanted(name) && !quiet;
            // The first pass also tells the effects that are off to stay still.
            if (running[name] !== on) {
                running[name] = on;
                effects[name][on ? "start" : "stop"]();
            }
        }
    }

    function remember(next) {
        preferences = next;
        store.set("localStorage", PREFERENCES, Object.keys(next).length ? JSON.stringify(next) : null);
    }

    function setUpPanel() {
        const panel = document.querySelector("[data-fx-panel]");
        if (!panel) {
            return () => {};
        }
        const toggles = [...panel.querySelectorAll("[data-fx-toggle]")];
        const note = (name) => panel.querySelector(`[data-fx-note="${name}"]`);
        const reflect = () => {
            for (const toggle of toggles) {
                toggle.checked = wanted(toggle.dataset.fxToggle);
            }
            note("quiet").hidden = !quiet;
            note("reduced").hidden = !lessMotion.matches;
        };
        const change = (next) => {
            remember(next);
            apply();
            reflect();
        };
        const all = (value) => Object.fromEntries(settings.effects.map((name) => [name, value]));

        for (const toggle of toggles) {
            toggle.addEventListener("change", () => {
                change({ ...preferences, [toggle.dataset.fxToggle]: toggle.checked });
            });
        }
        panel.querySelector('[data-fx-action="all-on"]').addEventListener("click", () => change(all(true)));
        panel.querySelector('[data-fx-action="all-off"]').addEventListener("click", () => change(all(false)));
        panel.querySelector('[data-fx-action="reset"]').addEventListener("click", () => change({}));

        const replay = panel.querySelector('[data-fx-action="replay"]');
        replay.hidden = !offered("boot");
        replay.addEventListener("click", (event) => {
            change({ ...preferences, boot: true });
            store.set("sessionStorage", BOOTED, null);
            if (quiet || !document.querySelector("[data-fx-type]")) {
                window.location.assign(replay.dataset.home);
                return;
            }
            panel.open = false;
            window.scrollTo(0, 0);
            // This click must not count as the one that skips the boot.
            event.stopPropagation();
            window.setTimeout(() => effects.boot.play(), 0);
        });

        panel.addEventListener("keydown", (event) => {
            if (event.key === "Escape" && panel.open) {
                panel.open = false;
                panel.querySelector("summary").focus();
            }
        });
        document.addEventListener("click", (event) => {
            if (panel.open && !panel.contains(event.target)) {
                panel.open = false;
            }
        });

        panel.hidden = false;
        return reflect;
    }

    // Before the first paint: hide what the boot is about to reveal.
    if (wanted("boot") && !store.get("sessionStorage", BOOTED)) {
        root.classList.add("fx-boot-pending");
        // Never leave a page blank if something goes wrong before the boot runs.
        window.setTimeout(() => {
            if (!running.boot) {
                root.classList.remove("fx-boot-pending");
            }
        }, 4000);
    }

    document.addEventListener("visibilitychange", () => {
        root.classList.toggle("fx-paused", document.hidden);
    });

    document.addEventListener("DOMContentLoaded", () => {
        quiet = Boolean(document.querySelector("[data-md-editor]"));
        memory = remembered();
        if (offered("pulse")) {
            statusBoard();
        }
        const reflect = setUpPanel();
        const refresh = () => {
            apply();
            reflect();
        };
        refresh();
        lessMotion.addEventListener("change", refresh);
        // A switch flipped in another tab applies here too.
        window.addEventListener("storage", (event) => {
            if (event.key === PREFERENCES) {
                preferences = readPreferences();
                refresh();
            }
        });
    });
})();
