/* FIFA World Cup 2026 — live "time left to predict" countdowns.
   Predictions lock 12h before kick-off. Kick-off is rendered as a UTC
   string in [data-kickoff]; here we turn it into a live countdown. */
(function () {
    "use strict";
    var LOCK_MS = 12 * 60 * 60 * 1000;

    function parseUTC(value) {
        if (!value) { return null; }
        // "2026-06-25 18:00:00" (server UTC) -> Date
        return new Date(value.replace(" ", "T") + "Z");
    }

    function humanize(ms) {
        var minutes = Math.floor(ms / 60000);
        var days = Math.floor(minutes / 1440);
        var hours = Math.floor((minutes % 1440) / 60);
        var mins = minutes % 60;
        if (days > 0) { return days + "d " + hours + "h left"; }
        if (hours > 0) { return hours + "h " + mins + "m left"; }
        return mins + "m left";
    }

    function tick() {
        var now = Date.now();
        var nodes = document.querySelectorAll(".wc-countdown[data-kickoff]");
        nodes.forEach(function (el) {
            var kickoff = parseUTC(el.getAttribute("data-kickoff"));
            if (!kickoff) { return; }
            var left = kickoff.getTime() - LOCK_MS - now;
            if (left > 0) {
                el.classList.add("wc-open");
                el.classList.remove("wc-locked");
                el.textContent = "Open · " + humanize(left);
            } else {
                el.classList.add("wc-locked");
                el.classList.remove("wc-open");
                el.textContent = "🔒 Locked";
            }
        });
    }

    document.addEventListener("DOMContentLoaded", function () {
        if (document.querySelector(".wc-countdown[data-kickoff]")) {
            tick();
            setInterval(tick, 1000);
        }
    });
})();
