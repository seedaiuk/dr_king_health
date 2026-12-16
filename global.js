
(function(){
    function restorePanelState(){
        try {
            var checkIds = ['forecast-content', 'log-changes-content', 'phase-content',
                            'goal-body-',
                            'log-agent-content-', 'log-node-content-',
                            'fc-agent-content-', 'fc-node-content-'];
            checkIds.forEach(function(id) {
                var elements = [];
                if (id.endsWith('-')) {
                    elements = Array.from(document.querySelectorAll('[id^="' + id + '"]'));
                } else {
                    var el = document.getElementById(id);
                    if (el) elements = [el];
                }
                elements.forEach(function(content) {
                    if (sessionStorage.getItem('panel_open_' + content.id) === '1') {
                        content.style.display = 'block';
                        var suffix = content.id.substring(id.length);
                        var arrow = document.getElementById(
                            (id === 'goal-body-' ? 'goal-arrow-' :
                             id === 'forecast-sub-' ? 'forecast-sub-arrow-' :
                             id === 'chart-content-' ? 'chart-arrow-' :
                             id.replace('-content', '-arrow')) + suffix);
                        if (arrow) {
                            arrow.classList.add('open');
                            arrow.textContent = '▲';
                        }
                        // Also restore agent header arrow open state
                        if (id === 'goal-body-') {
                            var panel = content.closest('.goal-panel');
                            var agentArrow = panel?.querySelector('.agent-header-arrow');
                            if (agentArrow) agentArrow.classList.add('open');
                        }
                    }
                });
            });
        } catch(e) {}

        // Restore saved log day (yesterday / today / tomorrow). Runs after the DOM
        // exists so the saved day is applied even when the log panel starts closed;
        // previously the auto-refresh reload always snapped back to Yesterday.
        try {
            var savedLogDay = sessionStorage.getItem('log_day') || 'today';
            switchLogDay(savedLogDay);
        } catch(e) {}
    }
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', restorePanelState);
    } else {
        restorePanelState();
    }
})();
