/* ==========================================================================
   BASARNAS / SAR SURABAYA — Core Shell & Operational UI Controller
   Menangani sidebar accordion, active route highlight, collapse state,
   mobile drawer, serta logout terpadu tanpa duplikasi event listener.
   ========================================================================== */
(function () {
    'use strict';

    const STORAGE_KEY_MINI = 'sar_sidebar_mini';

    function initSidebarNavigation() {
        const nav = document.querySelector('.nxl-navigation');
        if (!nav) return;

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
            if (!href || href === '#' || href.startsWith('javascript:')) return;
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

        if (bestMatch) {
            bestMatch.classList.add('active');
            const li = bestMatch.closest('.nxl-item');
            if (li) li.classList.add('active');

            const parentSubmenu = bestMatch.closest('.nxl-submenu');
            if (parentSubmenu) {
                const parentMenu = parentSubmenu.closest('.nxl-hasmenu');
                if (parentMenu) {
                    parentMenu.classList.add('nxl-trigger', 'active');
                }
            }
        } else {
            // Default: buka grup menu pertama jika tidak ada submenu cocok
            const firstGroup = nav.querySelector('.nxl-hasmenu');
            if (firstGroup) firstGroup.classList.add('nxl-trigger');
        }

        // 3. Accordion toggle for menu groups
        nav.querySelectorAll('.nxl-hasmenu > a.nxl-link').forEach(function (trigger) {
            const href = trigger.getAttribute('href') || '';
            if (href !== '#' && !href.startsWith('javascript:')) return;

            trigger.addEventListener('click', function (e) {
                e.preventDefault();
                const parent = this.closest('.nxl-hasmenu');
                if (!parent) return;

                // Expand sidebar if currently minimized on desktop
                if (document.documentElement.classList.contains('minimenu')) {
                    document.documentElement.classList.remove('minimenu');
                    localStorage.setItem(STORAGE_KEY_MINI, '0');
                }

                const isOpen = parent.classList.contains('nxl-trigger');
                nav.querySelectorAll('.nxl-hasmenu.nxl-trigger').forEach(function (other) {
                    if (other !== parent) other.classList.remove('nxl-trigger');
                });
                parent.classList.toggle('nxl-trigger', !isOpen);
            });
        });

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

        if (desktopToggle) {
            desktopToggle.addEventListener('click', function (e) {
                e.preventDefault();
                toggleSidebar();
            });
        }
        if (mobileToggle) {
            mobileToggle.addEventListener('click', function (e) {
                e.preventDefault();
                toggleSidebar();
            });
        }
        backdrop.addEventListener('click', closeMobileNav);
        window.addEventListener('resize', function () {
            if (window.innerWidth > 1024) closeMobileNav();
        });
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
