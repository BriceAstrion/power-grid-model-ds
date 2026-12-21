// SPDX-FileCopyrightText: Contributors to the Power Grid Model project <powergridmodel@lfenergy.org>
//
// SPDX-License-Identifier: MPL-2.0

(() => {
    "use strict";
    let strip, observer;
    let focusedFeeder;
    function overview(cy) {
        focusedFeeder = null;
        cy.fit(cy.elements(":visible"), 32);
    }

    // Follow the actual canvas dimensions, including intermediate panel transitions.
    function attachViewport() {
        const cy = window.cy;
        if (!cy || cy.destroyed() || !cy.container()) {
            setTimeout(attachViewport, 150);
            return;
        }
        let frame;
        function schedule() {
            cancelAnimationFrame(frame);
            frame = requestAnimationFrame(() => {
                if (cy.destroyed() || !cy.container()?.clientWidth || !cy.container().clientHeight) return;
                cy.resize();
                overview(cy);
            });
        }
        const viewport = new ResizeObserver(schedule);
        viewport.observe(cy.container());
        cy.on("layoutstop", schedule);
        cy.one("destroy", () => {
            viewport.disconnect();
            cancelAnimationFrame(frame);
            setTimeout(attachViewport, 150);
        });
    }
    attachViewport();

    function preview(item) {
        const cy = window.cy;
        if (!cy || cy.destroyed()) return;
        cy.batch(() => {
            cy.edges(".feeder-preview").removeClass("feeder-preview");
            if (item) cy.edges(".feeder-coloured").filter(edge =>
                String(edge.data("feeder_id")) === item.dataset.feeder
            ).addClass("feeder-preview");
        });
    }

    document.addEventListener("click", event => {
        const cy = window.cy;
        if (!cy || cy.destroyed()) return;
        const item = event.target.closest(".feeder-strip [data-feeder]");
        if (!item) return;
        if (focusedFeeder === item.dataset.feeder) return overview(cy);
        const edges = cy.edges(".feeder-coloured").filter(edge =>
            String(edge.data("feeder_id")) === item.dataset.feeder
        );
        // A shared substation can be far above the feeder. Frame its downstream nodes.
        const nodes = edges.connectedNodes();
        const local = nodes.filter(node => !node.connectedEdges(".feeder-coloured")
            .some(edge => String(edge.data("feeder_id")) !== item.dataset.feeder));
        const target = local.length ? local : nodes;
        if (target.length) {
            focusedFeeder = item.dataset.feeder;
            cy.fit(target, 55);
        }
    });

    function connect() {
        const next = document.querySelector(".feeder-strip");
        if (strip === next) return;
        if (strip) {
            if (focusedFeeder && window.cy && !window.cy.destroyed()) overview(window.cy);
            observer.disconnect();
            preview(null);
        }
        strip = next;
        if (!strip) return;
        const row = strip.parentElement;
        const left = row.querySelector(".feeder-left");
        const right = row.querySelector(".feeder-right");
        function ends() {
            left.disabled = strip.scrollLeft <= 1;
            right.disabled = strip.scrollLeft + strip.clientWidth >= strip.scrollWidth - 1;
        }
        function fit() {
            const available = row.clientWidth - row.firstElementChild.offsetWidth -
                parseFloat(getComputedStyle(row).columnGap);
            const items = strip.children;
            if (!items.length) return;
            const needed = items[items.length-1].getBoundingClientRect().right -
                items[0].getBoundingClientRect().left;
            row.classList.toggle("has-overflow", needed > available + 0.5);
            ends();
        }
        const move = direction => strip.scrollBy({
            left: direction * Math.max(70, strip.clientWidth - 85),
            behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth"
        });
        left.onclick = () => move(-1);
        right.onclick = () => move(1);
        strip.onscroll = ends;
        strip.addEventListener("wheel", e => {
            if (e.ctrlKey || e.shiftKey || e.deltaX || !e.deltaY) return;
            const old = strip.scrollLeft;
            strip.scrollLeft += e.deltaY * (e.deltaMode === 1 ? 16 : 1);
            if (old !== strip.scrollLeft) e.preventDefault();
        }, {passive: false});
        strip.onmouseover = strip.onfocusin = e => preview(e.target.closest("[data-feeder]"));
        strip.onmouseleave = strip.onfocusout = () => preview(null);
        observer = new ResizeObserver(fit);
        observer.observe(row);
        observer.observe(row.firstElementChild);
        const changes = new MutationObserver(fit);
        changes.observe(strip, {childList:true, subtree:true, characterData:true});
        fit();
    }
    const mount = new MutationObserver(() => {
        const legend = document.getElementById("electrical-quantity-legend");
        if (!legend) return;
        mount.disconnect();
        new MutationObserver(connect).observe(legend, {childList:true, subtree:true});
        connect();
    });
    mount.observe(document.body, {childList:true, subtree:true});
})();
