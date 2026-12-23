(function () {
  var root = document.documentElement;
  var last = null;
  function setAttr(state) {
    root.setAttribute('data-hub-fs-state', state === 'fullscreen' ? 'fullscreen' : 'normal');
  }
  function tick() {
    var v = root.getAttribute('data-hub-fs');
    if (!v || v === last) return;
    last = v;
    var state = v.split(':')[0];
    try {
      chrome.runtime.sendMessage({ hubFs: state }, function (resp) {
        if (chrome.runtime.lastError) return;
        if (resp && resp.ok) setAttr(state);
      });
    } catch (e) {}
  }
  try {
    chrome.runtime.sendMessage({ hubFs: 'query' }, function (resp) {
      if (chrome.runtime.lastError) return;
      if (resp && resp.state) setAttr(resp.state);
    });
  } catch (e) {}
  var rz = null;
  window.addEventListener('resize', function () {
    clearTimeout(rz);
    rz = setTimeout(function () {
      try {
        chrome.runtime.sendMessage({ hubFs: 'query' }, function (resp) {
          if (chrome.runtime.lastError) return;
          if (resp && resp.state) setAttr(resp.state);
        });
      } catch (e) {}
    }, 300);
  });
  setInterval(tick, 250);
})();
