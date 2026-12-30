// app/static/js/security.js
// Helper keamanan global: escapeHtml, escapeAttr, serta interceptor CSRF untuk fetch & jQuery AJAX.
(function () {
    'use strict';

    window.escapeHtml = function (value) {
        if (value === null || value === undefined) return '';
        return String(value)
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;')
            .replace(/'/g, '&#039;');
    };

    window.escapeAttr = window.escapeHtml;

    window.getCsrfToken = function () {
        const meta = document.querySelector('meta[name="csrf-token"]');
        return meta ? meta.getAttribute('content') || '' : '';
    };

    function isSameOrigin(url) {
        try {
            const parsed = new URL(url, window.location.href);
            return parsed.origin === window.location.origin;
        } catch (e) {
            return true;
        }
    }

    function needsCsrf(method) {
        const m = String(method || 'GET').toUpperCase();
        return m === 'POST' || m === 'PUT' || m === 'PATCH' || m === 'DELETE';
    }

    // Interceptor global window.fetch
    if (typeof window.fetch === 'function') {
        const originalFetch = window.fetch.bind(window);
        window.fetch = function (input, init) {
            const opts = Object.assign({}, init || {});
            const url = typeof input === 'string' ? input : (input && input.url) || '';
            const method = opts.method || (input && input.method) || 'GET';

            if (needsCsrf(method) && isSameOrigin(url)) {
                const token = window.getCsrfToken();
                if (token) {
                    const headers = new Headers(opts.headers || (input && input.headers) || {});
                    if (!headers.has('X-CSRFToken')) {
                        headers.set('X-CSRFToken', token);
                    }
                    opts.headers = headers;
                }
            }
            return originalFetch(input, opts);
        };
    }

    // Interceptor global jQuery AJAX
    function attachJqueryCsrf() {
        if (window.jQuery && typeof window.jQuery.ajaxSetup === 'function') {
            window.jQuery.ajaxSetup({
                beforeSend: function (xhr, settings) {
                    const url = settings.url || '';
                    if (needsCsrf(settings.type || settings.method) && isSameOrigin(url)) {
                        const token = window.getCsrfToken();
                        if (token) {
                            xhr.setRequestHeader('X-CSRFToken', token);
                        }
                    }
                },
            });
        }
    }

    attachJqueryCsrf();
    document.addEventListener('DOMContentLoaded', attachJqueryCsrf);
})();
