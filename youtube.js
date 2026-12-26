// The TV's YouTube section. Takes the place of the retro site's own code on /tv/youtube/ and drives the same set:
// same element ids and buttons, so the hub, the phone remote and tv.js treat it like any era.
// A list (subscriptions, a playlist, a channel) sits where the years are; its videos are the channels.
(() => {
  const $ = id => document.getElementById(id);
  const set = document.baseURI.match(/\/tv\/(\w+)\//)[1]; // which decade's set is on screen
  const main = document.querySelector('main'), lcd = $('lcdbar'), snow = $('tvstatic'), bar = $('yearbar');
  const OFF = 'Click on power button to turn on the TV';
  let lists = [], cur = -1, on = false, player, ready = false, fails = 0, dir = 1, tuneT, dial = 0;

  // The set's sounds. tv.js and sleep mode reach them under the name the retro site uses.
  const ctx = new AudioContext(), out = ctx.createGain(), sounds = {};
  out.connect(ctx.destination);
  window.Howler = { ctx, mute: m => { out.gain.value = m ? 0 : 1; } };
  for (const n of ['static', 'misc']) {
    fetch('/tv/' + set + '/sfx/' + n + '.ogg').then(r => r.arrayBuffer()).then(b => ctx.decodeAudioData(b)).then(b => { sounds[n] = b; }).catch(() => {});
  }
  let hiss;
  const play = (n, vol, ...span) => {
    if (!sounds[n]) return null;
    const s = ctx.createBufferSource(), g = ctx.createGain();
    s.buffer = sounds[n]; g.gain.value = vol; s.connect(g).connect(out); s.start(0, ...span);
    return s;
  };
  const click = () => play('misc', 1, 2, .05);
  const setStatic = show => {
    snow.style.transition = show ? 'none' : 'opacity 1s';
    // A little snow stays over the picture, but the 2010s set has a "No Signal" card here instead of snow.
    snow.style.opacity = show ? 1 : on && !snow.classList.contains('digital-no-signal') ? .04 : 0;
    if (hiss) hiss.stop();
    hiss = show ? play('static', .25) : null;
    if (hiss) hiss.loop = true;
  };

  const message = t => { clearTimeout(tuneT); setStatic(true); if (ready) player.stopVideo(); lcd.textContent = t; };

  // Like broadcast TV, a channel was already on before you got there: the first visit joins it a minute or two in,
  // and it keeps running while you watch something else. Only a video that follows another one starts at the top.
  function position(v, fromTop) {
    if (!v.secs) return 0; // live
    const now = Date.now() / 1000;
    if (fromTop) v.began = now;
    else if (!v.began || now - v.began > v.secs - 10) v.began = now - Math.min(30 + Math.random() * 120, v.secs / 3);
    return Math.floor(now - v.began);
  }

  function tune(fromTop) {
    clearTimeout(tuneT);
    if (!on || !ready) return;
    const l = lists[cur];
    if (!l || !l.videos) return message('LOADING...');
    if (!l.videos.length) return message('NO VIDEOS IN THIS LIST');
    setStatic(true);
    lcd.textContent = 'LOADING...';
    const v = l.videos[l.at];
    player.loadVideoById({ videoId: v.id, startSeconds: position(v, fromTop) });
    tuneT = setTimeout(failed, 8000); // a video that needs a sign-in never starts and never reports an error
    grow(l);
  }

  const seen = new Set(JSON.parse(localStorage.getItem('hubYouTubeSeen') || '[]'));
  function played(v) {
    if (seen.has(v.id)) return;
    seen.add(v.id);
    localStorage.setItem('hubYouTubeSeen', JSON.stringify([...seen].slice(-3000)));
  }
  // YouTube hands out the same 20-odd "For you" picks for hours. So that list keeps growing before it ends, with
  // videos related to three random ones on it, mixed so that one topic does not fill the evening.
  async function grow(l) {
    if (l.key !== 'home' || l.growing || !l.picks.length || l.at < l.videos.length - 10) return;
    l.growing = true;
    const pool = [...l.picks, ...l.videos];
    const got = await Promise.all([0, 1, 2].map(() => api('?related=' + pool[Math.floor(Math.random() * pool.length)].id).then(j => j.videos, () => [])));
    const skip = new Set([...seen, ...l.videos.map(v => v.id)]);
    const fresh = got.map(g => g.filter(v => !skip.has(v.id) && skip.add(v.id)).slice(0, 8));
    for (let i = 0; i < 8; i++) for (const g of fresh) if (g[i]) l.videos.push(g[i]);
    l.growing = false;
  }
  function failed() {
    const n = lists[cur].videos.length;
    if (++fails >= Math.min(n, 10)) return message('NO SIGNAL - THESE VIDEOS DO NOT PLAY HERE');
    channel(dir, 'skip'); // onwards the way they were surfing, or channel down bounces off this video
  }
  function channel(d, how) { // how: undefined = someone changed the channel, 'next' = the video ended, 'skip' = it will not play
    const l = lists[cur];
    if (!how) { click(); fails = 0; }
    dir = d;
    if ($('tvdial')) $('tvdial').querySelector('img').style.transform = 'rotate(' + (dial += 10 * d) + 'deg)';
    if (!on || !l || !l.videos || !l.videos.length) return;
    l.at = (l.at + d + l.videos.length) % l.videos.length;
    tune(how === 'next');
  }

  // YouTube only shows personal lists to the signed-in browser, so the youtube-ext extension reads the page for the hub.
  const hasExt = () => !!document.documentElement.dataset.youtubeExt;
  const readPage = path => new Promise(done => {
    if (!hasExt()) return done({});
    const end = page => { clearTimeout(t); removeEventListener('message', got); done(page || {}); };
    const got = e => { if (e.source === window && e.data && 'ytPage' in e.data && e.data.path === path) end(e.data.ytPage); };
    const t = setTimeout(end, 15000);
    addEventListener('message', got);
    postMessage({ ytFetch: path }, location.origin);
  });
  async function api(q) {
    const ask = async o => (await fetch('/api/youtube' + q, { headers: { 'X-Hub': '1' }, ...o })).json();
    let j = await ask();
    if (j.fetch) j = await ask({ method: 'POST', body: JSON.stringify(await readPage(j.fetch)) });
    if (j.error) throw new Error(j.error);
    return j;
  }
  async function pick(i) {
    if (!lists.length) return;
    cur = (i + lists.length) % lists.length;
    fails = 0; dir = 1;
    const l = lists[cur];
    localStorage.setItem('hubYouTubeList', l.key);
    drawLists();
    if ($('tvdial2')) $('tvdial2').querySelector('img').style.transform = 'rotate(' + cur * 36 + 'deg)';
    tune();
    if (l.videos && Date.now() - l.loaded < 18e5) return;
    try {
      const j = await api('?list=' + encodeURIComponent(l.key)), had = l.videos;
      const now = had && had.length && had[l.at];
      l.loaded = Date.now();
      if (l.key === 'home') { l.picks = j.videos; j.videos = j.videos.filter(v => !seen.has(v.id)); }
      if (now) { // refreshed while on air: keep the current video, swap the rest of the line-up
        const old = new Map(had.map(v => [v.id, v]));
        l.videos = j.videos.map(v => old.get(v.id) || v);
        l.at = l.videos.indexOf(now);
        if (l.at < 0) { l.videos.unshift(now); l.at = 0; }
        return grow(l);
      }
      l.videos = j.videos; l.at = 0;
      if (l.picks && !l.videos.length) { // all of them played before
        await grow(l);
        if (!l.videos.length) l.videos = l.picks;
      }
      if (l.pasted) { l.name = j.name; drawLists(); }
      if (lists[cur] === l) tune();
    } catch (e) { if (lists[cur] === l && on && !l.videos) message('CAN\'T LOAD THIS LIST: ' + e.message); }
  }
  function drawLists() {
    bar.replaceChildren(...lists.map((l, i) => {
      const s = document.createElement('span');
      s.className = 'year' + (i === cur ? ' selected' : ''); s.textContent = l.name;
      s.onclick = () => { click(); pick(i); };
      return s;
    }));
  }
  // From the phone: watch a pasted playlist or channel.
  window.hubAddList = key => {
    let i = lists.findIndex(l => l.key === key);
    if (i < 0) i = lists.push({ key, name: key, pasted: true }) - 1;
    pick(i);
  };

  function power() {
    on = !on;
    play('misc', 1, 0, .26);
    const f = $('myytplayer');
    f.style.visibility = on ? 'visible' : 'hidden'; f.style.zIndex = on ? 2 : 0;
    if ($('tvled')) $('tvled').style.opacity = on ? 1 : 0;
    if (+set[0] >= 5 && +set[0] < 9) $('tvknob').style.opacity = on ? 1 : 0;
    document.body.classList.toggle('tv-on', on); // lights the 2010s set's buttons
    fails = 0;
    if (!on) { clearTimeout(tuneT); if (ready) player.stopVideo(); setStatic(false); lcd.textContent = OFF; return; }
    if (lists.length) tune(); else load();
  }

  async function load() {
    setStatic(on); lcd.textContent = on ? 'LOADING...' : OFF;
    try {
      const j = await api('');
      lists = [...j.lists, ...lists.filter(l => l.pasted)];
      const last = localStorage.getItem('hubYouTubeList');
      if (last && last !== 'home' && last !== 'subs' && !lists.some(l => l.key === last)) lists.push({ key: last, name: last, pasted: true });
      if (!lists.length) return on && message('NO YOUTUBE LISTS - ' + (hasExt() ? 'SIGN IN TO YOUTUBE IN BRAVE' : 'ADD THE YOUTUBE-EXT EXTENSION TO BRAVE') + ', OR PASTE A PLAYLIST ON THE PHONE');
      await pick(Math.max(0, lists.findIndex(l => l.key === last)));
    } catch (e) { if (on) message('CAN\'T REACH YOUTUBE: ' + e.message); }
  }

  addEventListener('online', () => { fails = 0; if (on) lists.length ? pick(cur) : load(); });

  const guide = $('visitor-guide');
  document.body.append(guide);
  const menu = show => {
    const open = show ?? !guide.classList.contains('is-visible');
    guide.classList.toggle('is-visible', open); guide.setAttribute('aria-hidden', !open);
  };
  $('guide-shortcuts').innerHTML = [['Space', 'Power on and off'], ['↑ ↓', 'Next or previous video'], ['0–9', 'Pick a list'],
    ['+ −', 'PC volume'], ['F', 'Fullscreen'], ['H', 'Show or hide this help']]
    .map(([k, t]) => `<div class="guide-row"><kbd>${k}</kbd><span>${t}</span></div>`).join('');
  guide.querySelector('.guide-intro').textContent = 'Your YouTube lists, one video per channel.';
  guide.onclick = e => { if (e.target === guide || e.target.closest('[data-guide-close]')) menu(false); };

  const fullscreen = () => (document.fullscreenElement ? document.exitFullscreen() : document.documentElement.requestFullscreen()).catch(() => {});
  const bind = (id, f) => { if ($(id)) $(id).addEventListener('click', f); };
  const turn = f => e => f(e.offsetX < e.currentTarget.offsetWidth * .4 ? -1 : 1);
  for (const id of ['btn_power', 'tvknob']) bind(id, power);
  for (const id of ['btn_next', 'tvpanel_chup']) bind(id, () => channel(1));
  for (const id of ['btn_prev', 'tvpanel_chdn']) bind(id, () => channel(-1));
  for (const id of ['btn_menu', 'tvpanel_menu']) bind(id, () => menu());
  bind('tvdial', turn(channel));
  bind('tvdial2', turn(d => { click(); pick(cur + d); }));
  bind('tvtopknob', fullscreen);
  $('tubeglow').addEventListener('dblclick', () => { if (!document.fullscreenElement) fullscreen(); });
  document.addEventListener('keydown', e => {
    const k = e.which;
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    if (k === 32) power();
    else if (k === 38 || k === 39) channel(1);
    else if (k === 40 || k === 37) channel(-1);
    else if (k === 72) menu();
    else if (k === 27) menu(false);
    else if (k === 70) fullscreen();
    else if (k >= 48 && k <= 57 && k - 48 < lists.length) { click(); pick(k - 48); }
    else return;
    e.preventDefault();
  });

  // Clear out what only the retro site can do, then size the player like it does: 1000px wider on both sides,
  // which pushes YouTube's own title and buttons outside the set.
  for (const id of ['loader', 'tvfilters', 'iconreport', 'iconshare', 'iconsuggest', 'guide', 'hand', 'logo', 'credit', 'sidebar']) $(id)?.remove();
  bar.style.cssText = 'visibility:visible;display:flex;flex-wrap:wrap;gap:0 16px;left:22px;width:750px;font-size:15px;color:#aaa';
  const style = document.createElement('style');
  style.textContent = '#yearbar .year{cursor:pointer}#yearbar .selected{color:#0f0}';
  document.head.append(style);
  const box = $('myytplayer'), size = { left: box.offsetLeft - 1000, top: box.offsetTop, width: box.offsetWidth + 2000, height: box.offsetHeight };
  const api_js = document.createElement('script');
  window.onYouTubeIframeAPIReady = () => {
    player = new YT.Player('myytplayer', {
      host: 'https://www.youtube-nocookie.com', // watching on the TV must not write to the account's history
      ...size,
      playerVars: { autoplay: 0, controls: 0, disablekb: 1, fs: 0, iv_load_policy: 3, playsinline: 1, rel: 0, origin: location.origin },
      events: {
        onReady: () => { ready = true; player.setVolume(70); tune(); },
        onError: ({ data }) => {
          if (!on) return;
          clearTimeout(tuneT); tuneT = setTimeout(failed, 1000);
          if (data >= 100) played(lists[cur].videos[lists[cur].at]); // removed or not allowed here: it will not play next time either
        },
        onStateChange: ({ data }) => {
          if (!on) return;
          if (data === YT.PlayerState.PLAYING) {
            clearTimeout(tuneT); fails = 0; setStatic(false);
            const v = lists[cur].videos[lists[cur].at];
            played(v);
            lcd.textContent = v.title + (v.by ? ' - ' + v.by : '');
          } else if (data === YT.PlayerState.ENDED) {
            const l = lists[cur];
            // "For you" never runs out, so a finished video leaves it: surfing back must not land on a rerun
            if (l.key === 'home' && l.videos.length > 1) l.videos.splice(l.at--, 1);
            channel(1, 'next');
          }
        },
      },
    });
    Object.assign($('myytplayer').style, { left: size.left + 'px', top: size.top + 'px', width: size.width + 'px', height: size.height + 'px', visibility: 'hidden' });
    main.style.transform = 'scale(' + Math.min(innerWidth / 1082, innerHeight / 652) + ')';
    main.classList.remove('noclicky');
    main.style.opacity = 1; // tv.js takes over from here
  };
  api_js.src = 'https://www.youtube.com/iframe_api';
  document.head.append(api_js);
  load();
})();
