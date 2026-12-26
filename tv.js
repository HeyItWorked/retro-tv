// Runs inside the /tv app page, after the TV set's own code. Links the page to the hub and applies the TV-only look.
(() => {
  const section = location.pathname.split('/')[2];
  const set = document.baseURI.match(/\/tv\/(\w+)\//)[1]; // the decade's set on screen; YouTube borrows one
  const client = String(Math.random());
  const headers = { 'X-Hub': '1' };
  const post = (msg, extra) => fetch('/api/tv', { method: 'POST', headers, body: JSON.stringify({ client, ...msg }), ...extra });
  document.title = 'Old TV'; // the hub finds the window by this exact name
  localStorage.setItem('hubSection', section + '/' + location.search);
  if (!localStorage.getItem('hubHideState')) localStorage.setItem('hubHideState', '{"filters":true,"remote":true,"extras":true}');

  const power = () => document.getElementById('tvknob').click();
  const isOn = () => document.getElementById('myytplayer').style.visibility === 'visible';

  async function link() {
    let msg = { hello: true, section, set, title: 'TV app ' + section };
    for (;;) {
      try {
        const r = await post(msg);
        if (!r.ok) throw new Error('hub ' + r.status);
        const job = await r.json();
        if (job.replaced) { if (isOn()) power(); return; }
        msg = {};
        if (job.id) {
          try { msg = { id: job.id, ok: true, out: String((0, eval)(job.js)) }; }
          catch (e) { msg = { id: job.id, ok: false, out: String(e) }; }
        }
      } catch (e) { // hub restarting: say hello again when it is back
        await new Promise(r => setTimeout(r, 1000));
        msg = { hello: true, section, set, title: 'TV app ' + section };
      }
    }
  }
  addEventListener('pagehide', () => post({ bye: true }, { keepalive: true }));

  // The set's volume controls turn the PC's volume, like the phone remote does.
  const volume = up => fetch('/api/remote?cmd=' + (up ? 'volup' : 'voldown'), { headers });
  addEventListener('keydown', e => {
    const up = [187, 107, 61].includes(e.keyCode);
    if (e.ctrlKey || e.metaKey || !(up || [189, 109, 173].includes(e.keyCode))) return;
    e.preventDefault(); e.stopImmediatePropagation(); volume(up);
  }, true);
  addEventListener('click', e => {
    const k = e.target.closest('[id*=vol]');
    if (!k) return;
    e.stopImmediatePropagation();
    volume(/up$/.test(k.id) || (k.id.startsWith('knob') && e.offsetX >= k.offsetWidth * .45));
  }, true);

  // The set fades in once its lineup is loaded; before that there is nothing to restyle or switch on.
  const wait = setInterval(() => {
    const main = document.querySelector('main');
    if (main.style.opacity !== '1') return;
    clearInterval(wait);
    __VIEW__;
    link();
    // The browser keeps a page silent until someone touches it, and YouTube then never starts: static forever.
    // So a freshly opened set stays off until the first click or key. Era changes keep the permission.
    const audio = Howler.ctx || new AudioContext();
    if (audio.state === 'running' || navigator.userActivation.hasBeenActive) { if (!isOn()) power(); return; }
    const osd = document.getElementById('hub-osd');
    osd.textContent = 'CLICK THE TV TO SWITCH IT ON\n\nPHONE REMOTE\n';
    const address = document.createElement('span');
    address.style.font = '700 22px/1.4 monospace'; // the set's own pixel font makes digits hard to read
    address.textContent = '__REMOTE__';
    osd.append(address);
    osd.classList.add('show');
    const first = e => {
      if (!isOn()) { e.preventDefault(); e.stopImmediatePropagation(); }
      if (!e.isTrusted || !navigator.userActivation.hasBeenActive) return; // e.g. POWER from the phone: keep the hint up
      for (const t of ['click', 'keydown']) removeEventListener(t, first, true);
      osd.classList.remove('show');
      audio.resume();
      if (!isOn()) power();
    };
    for (const t of ['click', 'keydown']) addEventListener(t, first, true);
  }, 50);
})();
