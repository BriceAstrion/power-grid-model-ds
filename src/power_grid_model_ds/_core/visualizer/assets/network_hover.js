// SPDX-FileCopyrightText: Contributors to the Power Grid Model project <powergridmodel@lfenergy.org>
// SPDX-License-Identifier: MPL-2.0
(() => {
    "use strict";
    const tip = document.createElement("div");
    tip.id = "pgm-network-tip";
    tip.setAttribute("role","tooltip");
    tip.hidden = true;
    document.body.append(tip);
    const labels = {node:"Node", line:"Line", asym_line:"Asymmetric line", transformer:"Transformer",
                    generic_branch:"Branch",link:"Link"};
    let snapshot, unit, current, timer, point, frame;
    function add(parent, type, value) {
        const child = document.createElement(type);
        child.textContent = value;
        parent.append(child);
        return child;
    }
    function row(name, value) {
        const line = add(tip,"div","");
        add(line,"span",name);
        return add(line,"b",value);
    }
    function reading(value, scale=1) {
        if (Array.isArray(value)) return value.map(v=>reading(v,scale)).join(" / ");
        if (!Number.isFinite(value)) return "—";
        return (value === 0 ? 0 : value * scale).toLocaleString("en-US",{maximumSignificantDigits:5});
    }
    function status(v) {
        return v===1 ? "Closed" : v===0 ? "Open" : "—";
    }
    function draw() {
        const item = snapshot?.items[current?.id()];
        if (!item || item.group !== current.data("group")) { tip.hidden=true; return; }
        tip.replaceChildren();
        const head = add(tip,"div","");
        add(head,"strong",labels[item.group]+" "+current.id());
        add(head,"span",item.feeder===null?"Unassigned":"Feeder "+item.feeder);
        const active = snapshot.index !== null && snapshot.hasResults;
        if (item.group==="node") {
            if (active) {
                const vu = ["kV","MV"].includes(unit)?unit:"V";
                row("Voltage ("+vu+")", reading(item.u,snapshot.factors.V[vu]));
                row("Voltage ("+(unit==="%"?"%":"p.u.")+")",reading(item.pu,snapshot.factors["p.u."][unit] ?? 1));
                row("Status",item.energized===1?"Energised":item.energized===0?"De-energised":"—");
            }
        } else {
            const table=add(tip,"table","");
            function cells(values,type="td") {
                const tr=add(table,"tr","");
                for (const v of values) {
                    const cell=add(tr,type,v);
                    if (v==="Open") cell.className="pgm-open";
                }
            }
            cells(["Terminal","From node "+item.from[0],"To node "+item.to[0]],"th");
            cells(["Switch",status(item.from[1]),status(item.to[1])]);
            if (active) {
                const prefix = /^([kM]?)(W|var|VA)$/.exec(unit)?.[1] ?? "k";
                const scale = snapshot.factors.W[prefix + "W"];
                cells(["P ("+prefix+"W)",reading(item.p_from,scale),reading(item.p_to,scale)]);
                cells(["Q ("+prefix+"var)",reading(item.q_from,scale),reading(item.q_to,scale)]);
            }
        }
        const phases = Object.values(item).some(v=>Array.isArray(v)&&v.length===3);
        let caption = "Select a scenario to see readings.";
        if (snapshot.index !== null) {
            const [index, number, quantity] = snapshot.request;
            if (index == null) {
                caption = "Heatmap scenario " + number + " · Scenario index " + snapshot.index;
            } else {
                caption = "Network state · Scenario index " + snapshot.index;
                if (quantity && quantity !== "none" && Number.isInteger(number)
                    && number > 0 && number <= snapshot.count && number !== index + 1) {
                    caption += " · Heatmap shows scenario " + number;
                }
            }
            if (phases) caption += " · A / B / C";
            if (!snapshot.hasResults) caption += " · No calculated readings";
        } else if (!snapshot.count) {
            caption = "No scenario data available.";
        } else if (snapshot.request[0] != null) {
            caption = "Choose a scenario index from 0 to " + (snapshot.count - 1) + ".";
        } else if (snapshot.request[2] && snapshot.request[2] !== "none" && snapshot.request[1] != null) {
            caption = "Choose a heatmap scenario from 1 to " + snapshot.count + ".";
        }
        add(tip, "small", caption);
        tip.hidden=false;
        move();
    }
    function move() {
        if(tip.hidden || !point || frame) return;
        frame=requestAnimationFrame(()=>{
            frame=0;
            if(tip.hidden || !current) return;
            const r=current.cy().container().getBoundingClientRect();
            const l=Math.max(0,r.left)+5, t=Math.max(0,r.top)+5;
            const end=Math.min(innerWidth,r.right)-5, bottom=Math.min(innerHeight,r.bottom)-5;
            tip.style.maxWidth=Math.max(1,end-l)+"px";
            tip.style.minWidth=Math.min(280,Math.max(1,end-l))+"px";
            const w=tip.offsetWidth,h=tip.offsetHeight;
            const x=point.x+w+22<end?point.x+22:point.x-22-w;
            let y=point.y-h/2;
            if(x<l) y=point.y+h+26<bottom?point.y+22:point.y-h-22;
            tip.style.left=Math.max(l,Math.min(x,end-w))+"px";
            tip.style.top=Math.max(t,Math.min(y,bottom-h))+"px";
        });
    }
    function hide() {
        clearTimeout(timer);
        tip.hidden=true;
        current=null;
    }
    window.pgmHoverUpdate=(data,displayUnit)=>{
        snapshot=data;
        unit=displayUnit;
        if(current) draw();
    };
    function attach() {
        const cy=window.cy;
        if(!cy || cy.destroyed() || !cy.container()) { setTimeout(attach,200); return; }
        cy.on("mouseover mousemove","node, edge",e=>{
            const ev=e.originalEvent;
            if(!ev || ev.buttons || !Number.isFinite(ev.clientX)) return;
            point={x:ev.clientX,y:ev.clientY};
            if(current===e.target) { move(); return; }
            hide();
            current=e.target;
            timer=setTimeout(draw,110);
        });
        cy.on("mouseout mousedown tapstart drag pan zoom",hide);
        const el=cy.container();
        el.addEventListener("mouseleave",hide);
        // The legend can move the canvas without resizing it. Refresh hit testing
        // without fitting the graph or changing the user's zoom.
        const controls = new ResizeObserver(() => {
            hide();
            if (!cy.destroyed()) cy.resize();
        });
        document.querySelectorAll(".visualiser-header, .electrical-quantity-panel")
            .forEach(panel => controls.observe(panel));
        cy.one("destroy", () => {
            controls.disconnect();
            hide();
            el.removeEventListener("mouseleave", hide);
            setTimeout(attach, 200);
        });
    }
    window.addEventListener("resize", hide);
    window.addEventListener("blur",hide);
    document.addEventListener("scroll",hide,true);
    document.addEventListener("keydown",e=>{if(e.key==="Escape") hide();});
    attach();
})();
