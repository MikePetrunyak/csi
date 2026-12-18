(function(){
  function setActiveTab(idx){
    document.querySelectorAll('.csi-report-period-tab').forEach(function(btn){
      var tabIdx = parseInt(btn.getAttribute('data-tab-idx'), 10);
      var isActive = tabIdx === idx;
      btn.classList.toggle('is-active', isActive);
      btn.setAttribute('aria-selected', isActive ? 'true' : 'false');
    });
    document.querySelectorAll('.csi-report-tab-pane, .csi-report-meta-pane').forEach(function(pane){
      var paneIdx = parseInt(pane.getAttribute('data-tab-idx'), 10);
      pane.classList.toggle('is-active', paneIdx === idx);
    });
  }
  document.querySelectorAll('.csi-report-period-tab').forEach(function(btn){
    btn.addEventListener('click', function(){
      var idx = parseInt(btn.getAttribute('data-tab-idx'), 10);
      if (!isNaN(idx)) setActiveTab(idx);
    });
  });
})();
