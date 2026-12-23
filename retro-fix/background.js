var prevState = null;
chrome.runtime.onMessage.addListener(function (msg, sender, sendResponse) {
  if (!msg || !sender.tab || sender.tab.windowId == null) return;
  var wid = sender.tab.windowId;
  if (msg.hubFs === 'query') {
    chrome.windows.get(wid, {}, function (w) {
      sendResponse({ state: w && w.state === 'fullscreen' ? 'fullscreen' : 'normal' });
    });
    return true;
  }
  if (msg.hubFs === 'fullscreen' || msg.hubFs === 'normal') {
    chrome.windows.get(wid, {}, function (w) {
      if (msg.hubFs === 'fullscreen') {
        if (w && w.state && w.state !== 'fullscreen') prevState = w.state;
        chrome.windows.update(wid, { state: 'fullscreen' }, done);
      } else {
        var target = (prevState && prevState !== 'fullscreen') ? prevState : 'normal';
        chrome.windows.update(wid, { state: target }, done);
      }
    });
    function done() {
      if (chrome.runtime.lastError) { sendResponse({ ok: false, error: chrome.runtime.lastError.message }); return; }
      sendResponse({ ok: true });
    }
    return true;
  }
});
