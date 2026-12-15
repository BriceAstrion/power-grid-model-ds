// SPDX-FileCopyrightText: Contributors to the Power Grid Model project <powergridmodel@lfenergy.org>
// SPDX-License-Identifier: MPL-2.0

// Dash replaces the legend on selection changes. Delegate events to keep one set of listeners.
(() => {
    const selector = ".electrical-scale-bar[data-low]";
    const regular = new Intl.NumberFormat("en-US", { maximumFractionDigits: 3 });
    const whole = new Intl.NumberFormat("en-US", { maximumFractionDigits: 0 });
    const small = new Intl.NumberFormat("en-US", { maximumSignificantDigits: 3 });
    const precisionFormats = new Map();
    function formatter(value, digits, wholeThreshold) {
        if (!digits) return Math.abs(value) >= wholeThreshold ? whole : Math.abs(value) < 0.01 ? small : regular;
        if (!precisionFormats.has(digits)) {
            precisionFormats.set(digits, new Intl.NumberFormat("en-US", { maximumSignificantDigits: digits }));
        }
        return precisionFormats.get(digits);
    }
    let position = 0.5;

    function show(bar, fraction) {
        position = Math.min(1, Math.max(0, fraction));
        const low = Number(bar.dataset.low);
        const high = Number(bar.dataset.high);
        const value = low + (high - low) * position;
        const format = formatter(value, Number(bar.dataset.precision), Number(bar.dataset.wholeThreshold));
        const text = (format.format(value) + " " + bar.dataset.unit).trim();
        bar.style.setProperty("--scale-point", position * 100 + "%");
        bar.style.setProperty("--scale-width", bar.clientWidth + "px");
        bar.style.setProperty("--scale-offset", position * bar.clientWidth + "px");
        bar.dataset.reading = text;
    }

    function hide(event) {
        if (event.target.matches?.(selector)) delete event.target.dataset.reading;
    }

    function track(event) {
        const bar = event.target;
        if (!bar.matches?.(selector)) return;
        const rect = bar.getBoundingClientRect();
        // Map the inner edge of each border to the exact endpoint.
        show(bar, (event.clientX - rect.left - bar.clientLeft) / bar.clientWidth);
    }

    document.addEventListener("pointermove", track);
    document.addEventListener("pointerdown", track);
    document.addEventListener("pointerout", hide);
    document.addEventListener("pointercancel", hide);
    document.addEventListener("focusout", hide);
    document.addEventListener("focusin", event => {
        if (event.target.matches?.(selector + ":focus-visible")) show(event.target, 0.5);
    });
    document.addEventListener("keydown", event => {
        const bar = event.target;
        if (!bar.matches?.(selector)) return;
        if (event.key === "Escape") return hide(event);
        const step = event.shiftKey ? 0.1 : 0.01;
        const points = { Home: 0, End: 1, ArrowLeft: position - step, ArrowRight: position + step };
        if (Object.hasOwn(points, event.key)) {
            event.preventDefault();
            show(bar, Number(points[event.key].toFixed(6)));
        }
    });
})();
