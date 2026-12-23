// Passes the TV page's requests to background.js, the only part that may read YouTube.
document.documentElement.dataset.youtubeExt = '1';
addEventListener('message', async e => {
  if (e.source !== window || e.origin !== location.origin || !e.data || typeof e.data.ytFetch !== 'string') return;
  const page = await chrome.runtime.sendMessage(e.data.ytFetch).catch(() => null);
  postMessage({ ytPage: page, path: e.data.ytFetch }, location.origin);
});
