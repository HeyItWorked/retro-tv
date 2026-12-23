(function () {
  var applied = null, base = '';
  function center() {
    if (window.__hubFit) { window.__hubFit(); return; }
    var main = document.querySelector('main');
    var tv = document.getElementById('tvbackground') || document.getElementById('tvstencil');
    var right = document.getElementById('tvfilters') || document.getElementById('tvbuttons');
    if (!main || !tv || !right) return;
    var cur = main.style.transform || '';
    if (applied && cur === applied) {
      main.style.transform = base;
    } else {
      base = cur;
    }
    var l = tv.getBoundingClientRect().left;
    var r = right.getBoundingClientRect().right;
    var vw = document.documentElement.clientWidth;
    var dx = Math.round((vw - (r - l)) / 2 - l);
    applied = 'translateX(' + dx + 'px) ' + base;
    main.style.transform = applied;
  }
  function schedule() { setTimeout(center, 150); }
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', function () { setTimeout(center, 200); });
  } else {
    setTimeout(center, 200);
  }
  window.addEventListener('load', schedule);
  window.addEventListener('resize', schedule);
  setTimeout(center, 1200);
})();
