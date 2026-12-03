/* On a phone, put each bar's label above its bar instead of beside it.
   Beside it, the labels use up the width and the bars nearly vanish.
   charts.apply_hbar_layout draws the labels as annotations at x=0 (paper),
   yref "y"; only those are moved. No value is changed. */
(function () {
    var PHONE = "(max-width: 767.98px)";

    function isLabel(a) {
        return a.xref === "paper" && a.x === 0 && a.yref === "y" && a.xanchor === "left";
    }

    function wrap(text) {
        if (!text || text.length <= 40 || text.indexOf("<br>") >= 0) return text;
        var cut = text.lastIndexOf(" ", 40);
        return text.slice(0, cut) + "<br>" + text.slice(cut + 1);
    }

    function stack(gd) {
        if (!window.Plotly || !gd.layout || !window.matchMedia(PHONE).matches) return;
        var notes = gd.layout.annotations || [];
        if (!notes.some(function (a) { return isLabel(a) && a.yanchor !== "bottom"; })) return;
        var bars = [];
        (gd.data || []).forEach(function (t, i) { if (t.type === "bar") bars.push(i); });
        window.Plotly.update(gd, { width: 0.42, constraintext: "none" }, {
            "margin.l": 14,
            "margin.b": 66,
            "xaxis.tickangle": 0,
            "xaxis.nticks": 5,
            "xaxis.title.text": wrap(gd.layout.xaxis.title && gd.layout.xaxis.title.text),
            "yaxis.ticks": "",
            annotations: notes.map(function (a) {
                if (!isLabel(a)) return Object.assign({}, a, { xanchor: "left" });
                return Object.assign({}, a, { xshift: 0, yanchor: "bottom", yshift: 7 });
            })
        }, bars);
    }

    function watch(gd) {
        if (gd.dataset.stackWatch || !gd.on) return;
        gd.dataset.stackWatch = "1";
        gd.on("plotly_afterplot", function () { setTimeout(function () { stack(gd); }, 0); });
        stack(gd);
    }

    new MutationObserver(function () {
        document.querySelectorAll(".js-plotly-plot").forEach(watch);
    }).observe(document.documentElement, { childList: true, subtree: true });
})();
