// Theme management with 3-state cycle
(function () {
    'use strict';

    const THEME_KEY = 'app-theme';
    const THEMES = {
        LIGHT: 'light',
        DARK: 'dark',
        AUTO: 'auto'
    };

    // Get saved theme preference or default to auto
    function getSavedTheme() {
        return localStorage.getItem(THEME_KEY) || THEMES.AUTO;
    }

    function getSystemTheme() {
        if (window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches) {
            return THEMES.DARK;
        }
        return THEMES.LIGHT;
    }

    // Apply theme
    function applyTheme(preference) {
        let activeTheme = preference;

        // Resolve auto to actual theme
        if (preference === THEMES.AUTO) {
            activeTheme = getSystemTheme();
        }

        // Apply data-attribute
        document.documentElement.setAttribute('data-theme', activeTheme);

        // Update Icon (user requested: Icon represents CURRENT status)
        const icon = document.getElementById('theme-icon');
        if (icon) {
            if (preference === THEMES.AUTO) {
                icon.textContent = '🌓'; // Auto
            } else if (activeTheme === THEMES.DARK) {
                icon.textContent = '🌙'; // Dark (Moon)
            } else {
                icon.textContent = '☀️'; // Light (Sun)
            }
        }

        console.log('Theme applied:', preference, '(active:', activeTheme, ')');
    }

    // Toggle cycle: Auto -> Light -> Dark -> Auto
    function cycleTheme() {
        const current = getSavedTheme();
        let next;

        if (current === THEMES.AUTO) {
            next = THEMES.LIGHT;
        } else if (current === THEMES.LIGHT) {
            next = THEMES.DARK;
        } else {
            next = THEMES.AUTO;
        }

        localStorage.setItem(THEME_KEY, next);
        applyTheme(next);
    }

    // Initialize
    function init() {
        const saved = getSavedTheme();
        applyTheme(saved);

        const btn = document.getElementById('theme-toggle');
        if (btn) {
            btn.onclick = cycleTheme;
            // Add tooltip
            btn.title = "Theme: Auto -> Light -> Dark";
        }

        // Listen for system changes (only affects Auto mode)
        if (window.matchMedia) {
            window.matchMedia('(prefers-color-scheme: dark)').addListener(() => {
                if (getSavedTheme() === THEMES.AUTO) {
                    applyTheme(THEMES.AUTO);
                }
            });
        }
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();
