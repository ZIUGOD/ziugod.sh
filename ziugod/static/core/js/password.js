// Live password requirements: under every field marked data-password-rules a
// list says what is still missing, aspect by aspect, while the password is
// typed. It mirrors the server's rules (core/passwords.py), which have the last
// word. Used on the site and in the admin. The password is sent nowhere.
(() => {
    "use strict";

    const CELLS = 20;
    const KINDS = [
        ["lowercase", "lowercase letter", /\p{Ll}/gu],
        ["uppercase", "uppercase letter", /\p{Lu}/gu],
        ["digits", "digit", /\p{Nd}/gu],
        ["symbols", "symbol, such as ! # ? -", /\p{P}|\p{S}/gu],
    ];

    const plural = (count, noun) => {
        const [word, ...rest] = noun.split(",");
        return [`${count} ${word}${count === 1 ? "" : "s"}`, ...rest].join(",");
    };

    // Python's difflib quick_ratio, which Django compares passwords with.
    function ratio(a, b) {
        const left = new Map();
        for (const char of b) {
            left.set(char, (left.get(char) ?? 0) + 1);
        }
        let matches = 0;
        for (const char of a) {
            if (left.get(char) > 0) {
                matches += 1;
                left.set(char, left.get(char) - 1);
            }
        }
        return a.length + b.length ? (2 * matches) / (a.length + b.length) : 1;
    }

    function tooSimilar(password, values, limit) {
        const typed = Array.from(password.toLowerCase());
        return values.filter(Boolean).some((value) => {
            const low = value.toLowerCase();
            return [...low.split(/[^\p{L}\p{N}_]+/u), low].some((part) => {
                const chars = Array.from(part);
                const farLonger = typed.length >= 10 * chars.length && chars.length < (limit / 2) * typed.length;
                return !farLonger && ratio(typed, chars) >= limit;
            });
        });
    }

    // Each requirement: its text, and a check giving [met, progress].
    function requirements(input, rules) {
        const counted = (have, wanted) => [have >= wanted, `${Math.min(have, wanted)}/${wanted}`];
        const list = [
            {
                text: `at least ${plural(rules.minLength, "character")}`,
                check: (password) => counted(Array.from(password).length, rules.minLength),
            },
        ];
        for (const [key, noun, pattern] of KINDS) {
            if (rules[key] > 0) {
                list.push({
                    text: `at least ${plural(rules[key], noun)}`,
                    check: (password) => counted(password.match(pattern)?.length ?? 0, rules[key]),
                });
            }
        }
        if (rules.unique > 0) {
            list.push({
                text: `at least ${plural(rules.unique, "different character")}`,
                check: (password) => counted(new Set(password).size, rules.unique),
            });
        }
        if (!rules.lowercase && !rules.uppercase && !rules.symbols) {
            list.push({
                text: "not only numbers",
                check: (password) => [password !== "" && !/^\p{Nd}+$/u.test(password), ""],
            });
        }
        if (rules.personal.length || rules.personalFields.length) {
            list.push({
                text: "not similar to your name or e-mail",
                check: (password) => {
                    const typed = rules.personalFields.map((name) => input.form?.elements[name]?.value ?? "");
                    const values = [...rules.personal, ...typed];
                    return [password !== "" && !tooSimilar(password, values, rules.maxSimilarity), ""];
                },
            });
        }
        const confirm = document.getElementById(rules.confirm);
        if (confirm) {
            list.push({
                text: "typed the same twice",
                check: (password) => [password !== "" && confirm.value === password, ""],
            });
        }
        return list;
    }

    function element(tag, className, text) {
        const node = document.createElement(tag);
        node.className = className;
        if (text) {
            node.textContent = text;
        }
        return node;
    }

    function attach(input) {
        const rules = JSON.parse(input.dataset.passwordRules);
        const list = requirements(input, rules);
        const box = element("div", "pw-check");
        const bar = element("div", "pw-bar");
        bar.setAttribute("aria-hidden", "true");
        const summary = element("p", "pw-summary");
        summary.setAttribute("role", "status");
        const items = element("ul", "pw-rules");
        const rows = list.map(({ text }) => {
            const row = element("li", "pw-rule");
            const mark = element("span", "pw-mark");
            const progress = element("span", "pw-progress");
            row.append(mark, element("span", "pw-text", text), progress);
            items.append(row);
            return { row, mark, progress };
        });
        const footnote = element("p", "pw-note", "Common passwords are refused too: that is checked when you save.");
        box.append(bar, summary, items, footnote);
        (input.closest(".form-row, .term-field") ?? input.parentElement).append(box);

        function update() {
            let met = 0;
            list.forEach(({ check }, index) => {
                const [ok, progress] = check(input.value);
                const { row, mark, progress: shown } = rows[index];
                met += ok ? 1 : 0;
                row.classList.toggle("is-met", ok);
                mark.textContent = ok ? "[x]" : "[ ]";
                shown.textContent = progress ? `(${progress})` : "";
                row.setAttribute("aria-label", `${ok ? "done" : "missing"}: ${list[index].text} ${progress}`);
            });
            const done = met === list.length;
            const filled = Math.floor((met / list.length) * CELLS);
            bar.textContent = `[${"#".repeat(filled)}${"-".repeat(CELLS - filled)}]`;
            const text = done
                ? "✓ every requirement is met"
                : `${met}/${list.length} requirements met`;
            if (summary.textContent !== text) {
                summary.textContent = text; // announced only when it changes
            }
            box.classList.toggle("is-complete", done);
        }

        const watched = [
            input,
            document.getElementById(rules.confirm),
            ...rules.personalFields.map((name) => input.form?.elements[name]),
        ];
        for (const field of watched) {
            field?.addEventListener("input", update);
        }
        update();
    }

    const start = () => document.querySelectorAll("input[data-password-rules]").forEach(attach);
    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", start);
    } else {
        start();
    }
})();
