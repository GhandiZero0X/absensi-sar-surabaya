/* ==========================================================================
   BASARNAS / SAR SURABAYA — Core Shell & Operational UI Controller
   Menangani sidebar accordion, active route highlight, collapse state,
   mobile drawer, serta logout terpadu tanpa konflik dengan vendors.min.js.
   ========================================================================== */
(function () {
    'use strict';

    const STORAGE_KEY_MINI = 'sar_sidebar_mini';

    function clearVendorSidebarBindings(nav) {
        // Netralkan handler bawaan vendors.min.js (menuclick) agar tidak double-toggle
        if (typeof window.menuclick === 'function') {
            window.menuclick = function () {};
        }
        if (typeof window.horizontalmobilemenuclick === 'function') {
            window.horizontalmobilemenuclick = function () {};
        }
        if (window.jQuery) {
            window.jQuery('.nxl-navbar li').off('click');
            window.jQuery('.nxl-navbar > li').off('click');
            window.jQuery('#mobile-collapse').off('click');
        }
        if (nav) {
            nav.querySelectorAll('.nxl-submenu[style]').forEach(function (sub) {
                sub.removeAttribute('style');
            });
        }
    }

    function isAccordionHref(href) {
        if (!href) return true;
        const h = href.trim().toLowerCase();
        return h === '#' || h.startsWith('javascript:');
    }

    function initSidebarNavigation() {
        const nav = document.querySelector('.nxl-navigation');
        if (!nav) return;

        // Bersihkan binding & inline style bawaan vendors.min.js
        clearVendorSidebarBindings(nav);

        // 1. Restore desktop mini state
        if (window.innerWidth > 1024 && localStorage.getItem(STORAGE_KEY_MINI) === '1') {
            document.documentElement.classList.add('minimenu');
        }

        // 2. Active route detection & auto-open parent submenu
        const currentPath = window.location.pathname.replace(/\/+$/, '') || '/';
        const links = nav.querySelectorAll('a.nxl-link[href]');
        let bestMatch = null;
        let bestLen = -1;

        links.forEach(function (link) {
            const href = link.getAttribute('href');
            if (isAccordionHref(href)) return;
            try {
                const url = new URL(href, window.location.origin);
                const linkPath = url.pathname.replace(/\/+$/, '') || '/';
                if (currentPath === linkPath && linkPath.length > bestLen) {
                    bestMatch = link;
                    bestLen = linkPath.length;
                }
            } catch (e) {
                // ignore malformed href
            }
        });

        // Reset nxl-trigger yang mungkin disisakan script vendor sebelum menerapkan yang akurat
        nav.querySelectorAll('.nxl-hasmenu.nxl-trigger').forEach(function (el) {
            el.classList.remove('nxl-trigger');
        });

        if (bestMatch) {
            bestMatch.classList.add('active');
            const li = bestMatch.closest('.nxl-item');
            if (li) li.classList.add('active');

            const parentSubmenu = bestMatch.closest('.nxl-submenu');
            if (parentSubmenu) {
                parentSubmenu.removeAttribute('style');
                const parentMenu = parentSubmenu.closest('.nxl-hasmenu');
                if (parentMenu) {
                    parentMenu.classList.add('nxl-trigger', 'active');
                }
            }
        } else {
            const firstGroup = nav.querySelector('.nxl-hasmenu');
            if (firstGroup) firstGroup.classList.add('nxl-trigger');
        }

        // 3. Single capture-phase delegated click handler untuk seluruh sidebar
        //    Menjamin tidak pernah bentrok/double-toggle dengan handler jQuery dari vendors.min.js
        if (nav.dataset.sarNavBound !== '1') {
            nav.dataset.sarNavBound = '1';
            nav.addEventListener('click', function (e) {
                const link = e.target.closest('a.nxl-link');
                if (!link || !nav.contains(link)) return;

                const href = link.getAttribute('href') || '';
                const parentMenu = link.parentElement;
                const isGroupTrigger = parentMenu && parentMenu.classList.contains('nxl-hasmenu') && isAccordionHref(href);

                if (isGroupTrigger) {
                    e.preventDefault();
                    e.stopPropagation();
                    clearVendorSidebarBindings(nav);

                    // Expand sidebar jika sedang minimized di desktop
                    if (document.documentElement.classList.contains('minimenu')) {
                        document.documentElement.classList.remove('minimenu');
                        localStorage.setItem(STORAGE_KEY_MINI, '0');
                        parentMenu.classList.add('nxl-trigger');
                        const sub = parentMenu.querySelector(':scope > .nxl-submenu');
                        if (sub) sub.removeAttribute('style');
                        return;
                    }

                    const wasOpen = parentMenu.classList.contains('nxl-trigger');
                    nav.querySelectorAll('.nxl-hasmenu.nxl-trigger').forEach(function (other) {
                        if (other !== parentMenu) {
                            other.classList.remove('nxl-trigger');
                            const otherSub = other.querySelector(':scope > .nxl-submenu');
                            if (otherSub) otherSub.removeAttribute('style');
                        }
                    });
                    parentMenu.classList.toggle('nxl-trigger', !wasOpen);
                    const sub = parentMenu.querySelector(':scope > .nxl-submenu');
                    if (sub) sub.removeAttribute('style');
                } else if (!isAccordionHref(href)) {
                    // Link navigasi nyata: hentikan bubbling agar tidak ditahan listener vendor
                    e.stopPropagation();
                }
            }, true);
        }

        // 4. Desktop collapse & Mobile drawer toggle
        const desktopToggle = document.getElementById('desktopSidebarToggle');
        const mobileToggle = document.getElementById('mobile-collapse');
        let backdrop = document.getElementById('sarMobileBackdrop');
        if (!backdrop) {
            backdrop = document.createElement('div');
            backdrop.id = 'sarMobileBackdrop';
            backdrop.className = 'sar-mobile-backdrop';
            document.body.appendChild(backdrop);
        }

        function closeMobileNav() {
            document.documentElement.classList.remove('sar-mobile-nav-open');
            backdrop.classList.remove('show');
        }

        function toggleSidebar() {
            if (window.innerWidth <= 1024) {
                const opening = !document.documentElement.classList.contains('sar-mobile-nav-open');
                document.documentElement.classList.toggle('sar-mobile-nav-open', opening);
                backdrop.classList.toggle('show', opening);
            } else {
                const isMini = document.documentElement.classList.toggle('minimenu');
                localStorage.setItem(STORAGE_KEY_MINI, isMini ? '1' : '0');
            }
        }

        if (desktopToggle && desktopToggle.dataset.sarBound !== '1') {
            desktopToggle.dataset.sarBound = '1';
            desktopToggle.addEventListener('click', function (e) {
                e.preventDefault();
                e.stopPropagation();
                toggleSidebar();
            });
        }
        if (mobileToggle && mobileToggle.dataset.sarBound !== '1') {
            mobileToggle.dataset.sarBound = '1';
            mobileToggle.addEventListener('click', function (e) {
                e.preventDefault();
                e.stopPropagation();
                toggleSidebar();
            });
        }
        if (backdrop.dataset.sarBound !== '1') {
            backdrop.dataset.sarBound = '1';
            backdrop.addEventListener('click', closeMobileNav);
        }

        window.addEventListener('resize', function () {
            clearVendorSidebarBindings(nav);
            if (window.innerWidth > 1024) closeMobileNav();
        });

        // Guard tambahan setelah seluruh script jQuery ready selesai
        window.addEventListener('load', function () {
            clearVendorSidebarBindings(nav);
        });
        setTimeout(function () {
            clearVendorSidebarBindings(nav);
        }, 0);
    }

    function initLogoutButtons() {
        document.querySelectorAll('#headerSignOutBtn, [data-sar-logout="true"]').forEach(function (btn) {
            if (btn.dataset.sarBound === '1') return;
            btn.dataset.sarBound = '1';
            btn.addEventListener('click', async function (e) {
                e.preventDefault();
                const redirectTo = btn.dataset.redirectUrl || '/';
                try {
                    await fetch('/api/logout', { method: 'POST' });
                } catch (err) {
                    console.error('Gagal logout:', err);
                } finally {
                    window.location.href = redirectTo;
                }
            });
        });
    }

    // Utility namespace untuk modul SAR Surabaya
    window.SAR = {
        formatRupiah: function (val) {
            const num = Number(val || 0);
            return new Intl.NumberFormat('id-ID', {
                style: 'currency',
                currency: 'IDR',
                maximumFractionDigits: 0,
            }).format(isNaN(num) ? 0 : num);
        },
        formatNumber: function (val) {
            const num = Number(val || 0);
            return new Intl.NumberFormat('id-ID').format(isNaN(num) ? 0 : num);
        },
    };

    document.addEventListener('DOMContentLoaded', function () {
        initSidebarNavigation();
        initLogoutButtons();
    });
})();
