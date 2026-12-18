(function(){
  var tabsBar = document.getElementById('csi-report-period-tabs');
  var root = document.getElementById('csi-platform-report-root');
  if (!tabsBar || !root) return;
  function setActiveTab(idx){
    tabsBar.querySelectorAll('.obr-report-period-tab').forEach(function(btn){
      var tabIdx = parseInt(btn.getAttribute('data-tab-idx'), 10);
      var isActive = tabIdx === idx;
      btn.classList.toggle('is-active', isActive);
      btn.setAttribute('aria-selected', isActive ? 'true' : 'false');
    });
    root.querySelectorAll('.csi-report-tab-pane').forEach(function(pane){
      var paneIdx = parseInt(pane.getAttribute('data-tab-idx'), 10);
      pane.classList.toggle('is-active', paneIdx === idx);
    });
    root.querySelectorAll('.csi-report-meta-pane').forEach(function(pane){
      var paneIdx = parseInt(pane.getAttribute('data-tab-idx'), 10);
      pane.classList.toggle('is-active', paneIdx === idx);
    });
  }
  tabsBar.querySelectorAll('.obr-report-period-tab').forEach(function(btn){
    btn.addEventListener('click', function(){
      var idx = parseInt(btn.getAttribute('data-tab-idx'), 10);
      if (!isNaN(idx)) setActiveTab(idx);
    });
  });
})();
