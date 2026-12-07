/* ES5-kompatible Hilfsfunktionen für HTMX-CSRF, Select2 und Live-Updates */
(function () {
    "use strict";

    /**
     * Liest das CSRF-Token aus dem Meta-Tag und setzt es für alle HTMX-Requests.
     */
    function configureHtmxCsrf() {
        var meta = document.querySelector('meta[name="csrf-token"]');
        if (!meta) {
            return;
        }
        document.body.addEventListener("htmx:configRequest", function (event) {
            event.detail.headers["X-CSRFToken"] = meta.getAttribute("content");
        });
    }

    /**
     * Initialisiert Select2-Auswahlfelder, sofern jQuery und Select2 geladen sind.
     */
    function initSelect2() {
        if (window.jQuery && window.jQuery.fn && window.jQuery.fn.select2) {
            window.jQuery(".select2").select2({
                theme: "bootstrap-5",
                width: "100%"
            });
        }
    }

    /**
     * Verbindet sich mit dem WebSocket für Live-Updates pro Standort.
     */
    function connectLiveUpdates() {
        var indicator = document.getElementById("live-status-indicator");
        if (!indicator || !window.WebSocket) {
            return;
        }
        var protocol = window.location.protocol === "https:" ? "wss://" : "ws://";
        var socket = new WebSocket(protocol + window.location.host + "/ws/updates/");
        socket.onopen = function () {
            indicator.textContent = "Live";
            indicator.className = "badge bg-success ms-2";
        };
        socket.onmessage = function (msg) {
            try {
                var payload = JSON.parse(msg.data);
                document.body.dispatchEvent(new CustomEvent("pluvius:update", { detail: payload }));
            } catch (e) {
                // Ungültige Nachrichten still verwerfen
            }
        };
        socket.onclose = function () {
            indicator.textContent = "Offline";
            indicator.className = "badge bg-secondary ms-2";
        };
    }

    document.addEventListener("DOMContentLoaded", function () {
        configureHtmxCsrf();
        initSelect2();
        connectLiveUpdates();
    });
})();
