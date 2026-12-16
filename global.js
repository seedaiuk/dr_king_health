(function(){
    // ---- Theme toggle (dark/light) ----
    var themeEl = document.getElementById('nav-theme');
    var root = document.documentElement;

    function sunEl() { return themeEl.querySelector('.theme-sun'); }
    function moonEl() { return themeEl.querySelector('.theme-moon'); }

    function setTheme(theme) {
        root.setAttribute('data-theme', theme);
        localStorage.setItem('profile-theme', theme);
        if (themeEl) {
            var isLight = theme === 'light';
            sunEl().style.display = isLight ? 'block' : 'none';
            moonEl().style.display = isLight ? 'none' : 'block';
        }
    }

    function toggleTheme() {
        var current = root.getAttribute('data-theme') || 'dark';
        setTheme(current === 'dark' ? 'light' : 'dark');
    }

    if (themeEl) {
        themeEl.addEventListener('click', toggleTheme);
    }

    var saved = localStorage.getItem('profile-theme');
    setTheme(saved || 'dark');

    // ---- Refresh icon spin on click ----
    var refreshBtn = document.querySelector('.nav-refresh');
    if (refreshBtn) {
        refreshBtn.addEventListener('click', function() {
            var icon = refreshBtn.querySelector('.refresh-icon');
            refreshBtn.classList.add('refreshing');
            setTimeout(function() {
                refreshBtn.classList.remove('refreshing');
            }, 1200);
        });
    }

    // ---- Auto-reload after 1 minute ----
    setTimeout(function() { location.reload(); }, 60000);

})();
