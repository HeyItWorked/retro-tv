// Only list pages can be read: never watch, account or settings pages.
const LISTS = /^\/(feed\/(playlists|subscriptions)|playlist\?list=[\w-]+|@[\w.-]+\/videos|channel\/UC[\w-]{22}\/videos)?$/;

async function read(path) {
  const html = await (await fetch('https://www.youtube.com' + path, { credentials: 'include' })).text();
  const data = html.match(/var ytInitialData = (\{.*?\});<\/script>/s);
  return { signed_in: /"LOGGED_IN":true/.test(html), data: data ? JSON.parse(data[1]) : {} };
}

chrome.runtime.onMessage.addListener((path, sender, reply) => {
  if (!LISTS.test(path)) return;
  read(path).then(reply, () => reply(null));
  return true;
});
