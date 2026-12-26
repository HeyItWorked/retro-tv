#!/usr/bin/env python3
"""Local TV hub: serves the Old TV app and the phone remote that drives it."""
import http.server
import ipaddress
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

import youtube

ROOT = os.path.dirname(os.path.abspath(__file__))
HOME = os.path.expanduser("~")
PORT = 8765
THREAD_LOCK = threading.Lock()
_HOSTNAME = socket.gethostname().lower().split(".")[0]  # pc.home.lan is announced as pc.local


def remote_addresses():
    """Where a phone finds the hub: the short name, and the IP address for phones and routers that cannot look it up."""
    hosts = [_HOSTNAME + ".local"]
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("1.1.1.1", 80))  # sends nothing: it only makes the system pick the network it would use
            hosts.append(s.getsockname()[0])
        except OSError:  # offline
            pass
    return ["%s:%d" % (h, PORT) for h in hosts]


BRIDGE_CLI = os.path.join(HOME, "chrome-bridge", "cli.mjs")
NODE_BIN = os.path.join(HOME, ".local", "opt", "node-v26.15.1-linux-x64", "bin", "node")
# The TV app is a Chromium app window: the YouTube extension is MV3 and the set needs Chrome's autoplay rules.
BROWSER = next((b for b in ("brave-browser", "brave", "google-chrome", "google-chrome-stable", "chromium", "chromium-browser") if shutil.which(b)), "brave-browser")

REMOTE_CMDS = {
    "power": "POWER",
    "chup": "CH ▲",
    "chdown": "CH ▼",
    "menu": "MENU",
}

VIEW_MODES = ("filters", "remote", "tvonly", "whole", "plain")
ERAS = ["50s", "60s", "70s", "80s", "90s", "00s", "10s"]

FILTERS_READ_JS = r"""
(()=>{
  const cats=[...document.querySelectorAll('#tvfilters input[type=checkbox]')].map(c=>{
    const l=document.querySelector('label[for="'+c.id+'"]');
    return {id:c.id, label:(l?l.textContent:'').trim(), checked:c.checked};
  });
  const y=document.getElementById('yearbar');
  const years=y?[...y.children].map((c,i)=>({i:i, label:c.textContent.trim(), selected:c.className.indexOf('selected')>=0})):[];
  const lc=document.getElementById('lcdbar')||document.getElementById('lcdpanel');
  const current=lc?lc.textContent.trim().slice(0,80):null;
  return JSON.stringify({cats:cats, years:years, current:current});
})()
"""

VIEW_JS = r"""
(()=>{
  const st = (()=>{try{const x=JSON.parse(localStorage.getItem('hubHideState')||'{}'); return (x&&typeof x==='object')?x:{};}catch(e){return {};}})();
  const mode = __MODE__;
  if(mode==='filters') st.filters=!st.filters;
  else if(mode==='remote') st.remote=!st.remote;
  else if(mode==='tvonly'){ const all=st.filters&&st.remote&&st.extras; st.filters=!all; st.remote=!all; st.extras=!all; }
  else if(mode==='whole') st.whole=!st.whole;
  else if(mode==='plain') st.plain=!st.plain;
  try{ localStorage.setItem('hubHideState', JSON.stringify(st)); }catch(e){}
  const FLAT=location.hostname.startsWith('10s'); // website tab only: in the app every set gets the tube look, the 2010s one included
  const TV_CSS=`
    #myytplayer{pointer-events:none;clip-path:var(--hub-clip)} /* it is 1000px wider than the set: a stray click beside the TV would pause it, and wide videos show there */
    #hub-crt{display:block!important}
    #hub-osd{position:absolute;left:8%;right:8%;bottom:9%;color:#5dff6a;font:16px/1.25 cpufont,monospace;text-shadow:0 0 6px #0b0,1px 1px 0 #000,-1px -1px 0 #000;opacity:0;transition:opacity .5s;overflow:hidden;white-space:pre-wrap}
    #hub-osd.show{opacity:.95;transition:none}
    #hub-osd b{display:block;font-size:26px;font-weight:400}`;
  const ROOM_CSS=`
    #hub-room{display:block!important;position:fixed;inset:0;z-index:60;pointer-events:none;mix-blend-mode:lighten;
      background:radial-gradient(ellipse 95vw 90vh at var(--sx) var(--sy),#211c1c,#120f10 60%,#070606);
      --mx:calc((var(--r) - var(--l))*.03);--my:calc((var(--b) - var(--t))*.02);
      -webkit-mask:linear-gradient(90deg,#000 calc(var(--l) + var(--mx)),transparent calc(var(--l) + 2*var(--mx)),transparent calc(var(--r) - 2*var(--mx)),#000 calc(var(--r) - var(--mx))),linear-gradient(#000 calc(var(--t) + var(--my)),transparent calc(var(--t) + 3*var(--my)),transparent var(--b),#000 var(--b))}
    #hub-room::before{content:"";position:absolute;inset:0;opacity:0;transition:opacity 1.2s;background:radial-gradient(ellipse 80vw 85vh at var(--sx) var(--sy),#4a4f5d,#292d37 50%,transparent)}
    [data-hub-power=on]~#hub-room::before{opacity:.8;animation:hub-flicker 9s ease-in-out infinite}
    body.immersive-mode #hub-room{display:none!important}
    @keyframes hub-flicker{0%,100%{opacity:.85}13%{opacity:.7}21%{opacity:.95}38%{opacity:.75}52%{opacity:1}67%{opacity:.8}81%{opacity:.65}90%{opacity:.9}}`;
  const CRT_CSS=`
    #myytplayer{filter:sepia(.12) saturate(1.3) brightness(1.2)} /* warm phosphor, and makes up for the light the lines below take */
    #hub-crt{transition:background 1s}
    [data-hub-power=off] #hub-crt{background:rgba(0,0,0,.6)}
    #hub-crt::before{content:"";position:absolute;inset:0;background:radial-gradient(ellipse 60% 45% at 28% 12%,rgba(255,255,255,.05),transparent),radial-gradient(ellipse 75% 75%,rgba(255,176,96,.07),transparent 70%),radial-gradient(ellipse 75% 75%,transparent 65%,rgba(0,0,0,.22)),repeating-linear-gradient(rgba(0,0,0,.08) 0 1px,transparent 1px 2px)}
    #hub-crt::after{content:"";position:absolute;inset:0;opacity:0}
    [data-hub-anim=on] #hub-crt::after{background:#000;animation:hub-warm 1.4s ease-out}
    [data-hub-anim=off] #hub-crt::after{background:#fff;box-shadow:0 0 30px #cdf;animation:hub-collapse .6s ease-out}
    @keyframes hub-warm{0%{opacity:1}100%{opacity:0}}
    @keyframes hub-collapse{0%{opacity:.8;transform:none}35%{opacity:1;transform:scale(1,.008)}70%{opacity:1;transform:scale(.012,.01)}100%{opacity:0;transform:scale(.008)}}
    @media(prefers-reduced-motion:reduce){#hub-crt::after,#hub-room::before{animation:none!important}}`;
  let css='';
  if(st.filters) css+='#tvfilters{display:none!important}';
  if(st.remote) css+='#tvbuttons,#iconreport,#iconshare,#iconsuggest,#remotestatus,#guide{display:none!important}';
  if(st.extras) css+='#yearbar,#logo,#hand,#credit,#lcdbar,#sidebar,nav#sidebar,#glass,.tvcurtain{display:none!important}::-webkit-scrollbar{display:none!important}html.hub-idle,html.hub-idle *{cursor:none!important}'+TV_CSS;
  if(st.extras&&!st.plain) css+=ROOM_CSS+(FLAT?'':CRT_CSS);
  let el=document.getElementById('hub-view-hide');
  if(!el){ el=document.createElement('style'); el.id='hub-view-hide'; document.head.appendChild(el); }
  if(el.textContent!==css) el.textContent=css; // status polls re-run this; rewriting would restart animations
  const main=document.querySelector('main');
  if(main){
    if(window.__hubBase===undefined) window.__hubBase=main.style.transform||'';
    let room=document.getElementById('hub-room'), crt=document.getElementById('hub-crt');
    const tube=document.getElementById('tubeglow')||document.getElementById('tvstatic');
    if(!room){ room=document.createElement('div'); room.id='hub-room'; room.style.display='none'; document.body.appendChild(room); }
    if(!crt && tube){
      crt=document.createElement('div'); crt.id='hub-crt';
      crt.style.cssText='display:none;position:absolute;z-index:2;pointer-events:none;overflow:hidden;left:'+tube.offsetLeft+'px;top:'+tube.offsetTop+'px;width:'+tube.offsetWidth+'px;height:'+tube.offsetHeight+'px;border-radius:'+getComputedStyle(tube).borderRadius;
      const o=document.createElement('div'); o.id='hub-osd'; crt.appendChild(o); main.appendChild(crt);
    }
    const fit=function(){
      if(document.body.classList.contains('immersive-mode')) return;
      const ifr=document.getElementById('myytplayer');
      const sta=document.getElementById('tvstatic');
      const pairs=[[ifr,'__hubIframeGeom'],[sta,'__hubStaticGeom']];
      if(!document.fullscreenElement){
        for(const pr of pairs){
          const el=pr[0]; if(!el) continue;
          const s=el.style;
          if(s.width && s.width.indexOf('%')<0 && s.height && s.height.indexOf('%')<0){
            window[pr[1]]={left:s.left, top:s.top, width:s.width, height:s.height};
          }
        }
      } else {
        for(const pr of pairs){
          const el=pr[0]; if(!el) continue;
          const g=window[pr[1]], s=el.style;
          if(g){ s.left=g.left; s.top=g.top; s.width=g.width; s.height=g.height; }
          else if(el===ifr){ s.left=''; s.top=''; s.width=''; s.height=''; }
        }
        if(ifr){ ifr.style.zIndex = (ifr.style.visibility === 'hidden') ? '0' : '2'; }
        if(sta && parseInt(sta.style.zIndex || '0', 10) > 1000) sta.style.zIndex = '2';
        if(tube) tube.style.visibility='visible';
      }
      if(ifr&&sta&&tube){
        const l=Math.min(sta.offsetLeft,tube.offsetLeft), r=Math.max(sta.offsetLeft+sta.offsetWidth,tube.offsetLeft+tube.offsetWidth);
        main.style.setProperty('--hub-clip','inset(0 '+(ifr.offsetLeft+ifr.offsetWidth-r)+'px 0 '+(l-ifr.offsetLeft)+'px)');
      }
      main.style.transform=window.__hubBase;
      let minL=Infinity,maxR=-Infinity,minT=Infinity,maxB=-Infinity;
      for(const c of main.children){
        if(st.extras && c.id!=='tvbackground' && c.id!=='tvstencil') continue;
        if(c.id==='glass'||c.id==='myytplayer'||c.classList.contains('tvcurtain')) continue;
        const cs=getComputedStyle(c);
        if(cs.display==='none'||cs.visibility==='hidden') continue;
        const r=c.getBoundingClientRect();
        if(r.width<5||r.height<5) continue;
        minL=Math.min(minL,r.left); maxR=Math.max(maxR,r.right);
        minT=Math.min(minT,r.top); maxB=Math.max(maxB,r.bottom);
      }
      if(!isFinite(minL)) return;
      const vw=document.documentElement.clientWidth, vh=window.innerHeight;
      if(st.extras){
        const w=maxR-minL, h=maxB-minT;
        const scr=document.getElementById('tubeglow')||document.getElementById('tvstatic');
        let sy=(minT+maxB)/2, sh=0;
        if(scr){ const sr=scr.getBoundingClientRect(); if(sr.height>5 && sr.width>5){ sy=(sr.top+sr.bottom)/2; sh=sr.height; } }
        // whole: the full set stands on the bottom edge. Otherwise close-up: fill the width, never crop the screen.
        const k=st.whole ? Math.min(vw/w,vh*0.98/h) : Math.min((vw-16)/w,(vh-16)/(sh||h));
        const cx=(minL+maxR)/2, y0=st.whole?vh:vh/2, cy=st.whole?maxB:sy;
        main.style.transform='translate('+(vw/2)+'px,'+y0+'px) scale('+k.toFixed(4)+') translate('+(-cx)+'px,'+(-cy)+'px) '+window.__hubBase;
        const sr=(tube||main).getBoundingClientRect();
        const box={l:vw/2-w/2*k, r:vw/2+w/2*k, t:y0+(minT-cy)*k, b:y0+(maxB-cy)*k, sx:(sr.left+sr.right)/2, sy:(sr.top+sr.bottom)/2};
        for(const p in box) room.style.setProperty('--'+p, box[p].toFixed(1)+'px');
      } else {
        const dx=Math.round((vw-(maxR-minL))/2-minL);
        main.style.transform='translateX('+dx+'px) '+window.__hubBase;
      }
      window.__hubExpected=main.style.transform;
    };
    fit();
    setTimeout(fit, 150);
    window.__hubFit=fit;
    if(!window.__hubTvHook && crt){
      window.__hubTvHook=true;
      const osd=document.getElementById('hub-osd'), lcd=document.getElementById('lcdbar'), ifr=document.getElementById('myytplayer');
      let osdT, idleT, title=lcd?lcd.textContent:'';
      const show=(big,small)=>{
        const b=document.createElement('b'); b.textContent=big; osd.replaceChildren(b,small);
        osd.classList.add('show'); clearTimeout(osdT); osdT=setTimeout(()=>osd.classList.remove('show'),4500);
      };
      const powered=()=>ifr.style.visibility==='visible'?'on':'off';
      main.dataset.hubPower=powered();
      new MutationObserver(()=>{
        const p=powered(); if(p===main.dataset.hubPower) return;
        main.dataset.hubPower=main.dataset.hubAnim=p;
        if(p==='off'){ osd.classList.remove('show'); title=''; }
      }).observe(ifr,{attributes:true,attributeFilter:['style']});
      if(lcd) new MutationObserver(()=>{
        const t=lcd.textContent.trim();
        if(!t||t===title||powered()==='off'||/^LOADING/.test(t)) return;
        title=t; const y=document.querySelector('#yearbar .selected');
        show(y?y.textContent:'', t);
      }).observe(lcd,{childList:true,characterData:true,subtree:true});
      const volume=()=>setTimeout(()=>{
        const yt=window.YT&&YT.get&&YT.get('myytplayer');
        if(powered()==='off'||!yt||!yt.getVolume) return;
        const n=Math.round(yt.getVolume()/5); show('VOLUME','|'.repeat(n)+'-'.repeat(20-n));
      },250);
      document.addEventListener('keydown',e=>{ if([187,107,61,189,109,173].includes(e.keyCode)) volume(); },true);
      document.addEventListener('click',e=>{ if(e.target.closest&&e.target.closest('[id*=vol]')) volume(); },true);
      document.addEventListener('mousemove',()=>{
        document.documentElement.classList.remove('hub-idle'); clearTimeout(idleT);
        idleT=setTimeout(()=>document.documentElement.classList.add('hub-idle'),3000);
      },{passive:true});
      if(tube) tube.addEventListener('dblclick',()=>{ if(document.fullscreenElement) document.exitFullscreen(); });
    }
    if(window.__hubFsHookV!==4){
      window.__hubFsHookV=4;
      document.addEventListener('fullscreenchange', function(){
        [0,300,700,1200,1800,2500].forEach(function(t){ setTimeout(function(){ try{ window.__hubFit && window.__hubFit(); }catch(e){} }, t); });
      });
      window.addEventListener('resize', function(){ clearTimeout(window.__hubResizeT); window.__hubResizeT=setTimeout(function(){ try{ window.__hubFit && window.__hubFit(); }catch(e){} }, 150); });
      // the site resets the transform on power/fullscreen/tune-in; refit in the same frame so its own layout never flashes
      new MutationObserver(function(){
        if(window.__hubExpected && main.style.transform!==window.__hubExpected) window.__hubFit();
      }).observe(main,{attributes:true,attributeFilter:['style']});
    }
  }
  return JSON.stringify({filters:!!st.filters, remote:!!st.remote, extras:!!st.extras, tvonly: !!(st.filters&&st.remote&&st.extras), whole:!!st.whole, plain:!!st.plain});
})()
"""


class LocalTv:
    """The /tv app page. It long-polls /api/tv, runs the script it is handed and posts the result back."""

    def __init__(self):
        self.cond = threading.Condition()
        self.client = self.job = self.result = None
        self.info, self.waiting, self.seen, self.n = {}, False, 0, 0

    def tab(self):
        with self.cond:
            alive = self.client and (self.waiting or time.time() - self.seen < 3)
            return dict(self.info, id="local") if alive else None

    def poll(self, msg):
        """One round trip of the page: take its last result, hand it the next job (or nothing after 10 s)."""
        with self.cond:
            if msg.get("hello"):  # the newest page is the TV; an older one is told to switch off
                self.client = msg["client"]
                self.info = {"section": msg["section"], "set": msg["set"], "title": msg["title"], "url": ""}
                self.job = None
                self.cond.notify_all()
            if msg.get("client") != self.client:
                return {"replaced": True}
            if msg.get("bye"):
                self.client = None
                self.cond.notify_all()
                return {}
            if "id" in msg:
                self.result = msg
                self.cond.notify_all()
            self.waiting = True
            self.cond.wait_for(lambda: self.job or self.client != msg["client"], 10)
            if self.client != msg["client"]:
                return {"replaced": self.client is not None}
            self.waiting, self.seen = False, time.time()
            job, self.job = self.job, None
            return job or {}

    def run(self, js, timeout=8):
        """Run js in the page. Same result shape as the chrome-bridge CLI, None if the page did not answer."""
        with self.cond:
            self.n += 1
            n, self.result = self.n, None
            self.job = {"id": n, "js": js}
            self.cond.notify_all()
            if not self.cond.wait_for(lambda: self.result and self.result["id"] == n, timeout):
                self.job = None
                return None
            r = self.result
        return subprocess.CompletedProcess([], 0 if r["ok"] else 1, r["out"] if r["ok"] else "", "" if r["ok"] else r["out"])

    def goto(self, section):
        old = self.client
        page = section + "/" + ("?set=" + self.info["set"] if section == "youtube" else "")
        if not self.run("setTimeout(()=>location.assign('/tv/%s'),50);1" % page):
            return None
        with self.cond:
            ok = self.cond.wait_for(lambda: self.client not in (old, None), 15)
        return subprocess.CompletedProcess([], 0 if ok else 1, "", "" if ok else "the TV page did not come back")


LOCAL_TV = LocalTv()
TV_SECTIONS = [*ERAS, "youtube"]


def start_tv_app(wait=20):
    """Open the TV app window (same as `start.sh tv`) when none is registered; returns its tab or None."""
    if LOCAL_TV.tab():
        return LOCAL_TV.tab()
    x11("wmctrl", "-F", "-c", "Old TV")  # a window that lost its link: without this every press opens one more
    try:
        subprocess.run(["systemd-run", "--user", "--collect", "--quiet", BROWSER,
                        "--app=http://localhost:%d/tv" % PORT], capture_output=True, timeout=15)
    except (OSError, subprocess.SubprocessError):
        pass
    end = time.time() + wait
    while time.time() < end:
        t = LOCAL_TV.tab()
        if t:
            return t
        time.sleep(0.25)
    return None


def tv_file(path, host):
    """/tv/<era>/<file>: the era's TV set and lineup, fetched live from the site and served from this origin.

    The site's own code runs unmodified except for its address, so its channel list keeps working when they change it.
    """
    m = re.fullmatch(r"/tv/(%s)/([\w./-]*)" % "|".join(ERAS), path)
    if not m or ".." in m[2]:
        return 404, "text/plain", b"not found"
    era, name = m.groups()
    site = "https://%s.myretrotvs.com" % era
    try:
        with urllib.request.urlopen(urllib.request.Request(
                "%s/%s" % (site, name), headers={"User-Agent": "tv-hub"}), timeout=15) as r:
            ctype, data = r.headers.get("Content-Type", ""), r.read()
    except urllib.error.HTTPError as e:
        return e.code, "text/plain", b"the TV site answered with an error"
    except OSError:
        if not name:  # keeps the window's title, and comes back by itself
            return 502, "text/html; charset=utf-8", b"""<!doctype html><title>Old TV</title><meta http-equiv="refresh" content="10">
<body style="background:#000;color:#5dff6a;font:24px monospace;padding:2em">NO SIGNAL<br><br>The TV site is unreachable. Check the internet connection."""
        return 502, "text/plain", b"the TV site is unreachable, check the internet connection"
    if re.search("html|css|javascript", ctype):
        text = data.decode("utf-8")
        text = text.replace(site, "http://" + host)  # YouTube only talks to the page address it was given
        text = re.sub(r"""(["'(])/(?=assets/|img/|d\.json|favicon|manifest)""", r"\1/tv/%s/" % era, text)
        if not name:
            text = text.replace("</body>", '<script src="/tv/tv.js"></script></body>')
        data = text.encode()
    return 200, ctype, data


def youtube_page(era, host):
    """The YouTube section: a decade's TV set with youtube.js in the place of the retro site's code."""
    code, ctype, data = tv_file("/tv/%s/" % era, host)
    if code == 200:
        html = re.sub(r"<script\b.*?</script>", "", data.decode(), flags=re.S)
        html = html.replace("<head>", '<head><base href="/tv/%s/">' % era, 1)
        data = html.replace("</body>", '<script src="/tv/youtube.js"></script><script src="/tv/tv.js"></script></body>').encode()
    return code, ctype, data


def bridge(*args):
    if len(args) > 1 and args[1] == "id:local":
        if args[0] == "eval":
            return LOCAL_TV.run(args[2])
        if args[0] == "nav":
            return LOCAL_TV.goto(re.search(r"//(\w+)\.", args[2])[1])
        return None
    try:
        return subprocess.run(
            [NODE_BIN, BRIDGE_CLI, *args], capture_output=True, text=True, timeout=20
        )
    except Exception:
        return None


def retro_tab():
    return LOCAL_TV.tab() or site_tab()


def site_tab():
    r = bridge("tabs")
    if not r or r.returncode != 0:
        return None
    s = r.stdout.strip()
    i = s.find("[")
    if i < 0:
        return None
    try:
        tabs = json.loads(s[i:])
    except Exception:
        return None
    decade = re.compile(r"^[0-9]{2}s\.myretrotvs\.com$")
    fallback = None
    for t in tabs:
        try:
            host = (urllib.parse.urlparse(t.get("url", "")).hostname or "").lower()
        except Exception:
            host = ""
        if host.endswith("myretrotvs.com"):
            if decade.match(host):
                return t
            if fallback is None:
                fallback = t
    return fallback


YOUTUBE = youtube.YouTube()

KEY_FALLBACK = {"POWER": 32, "CH ▲": 38, "CH ▼": 40, "MENU": 72}


def remote_click(label, tab=None):
    tab = tab or retro_tab()
    if not tab:
        tab = start_tv_app()
    if not tab:
        return 404, {"error": "no TV open, and the TV app did not start"}
    if tab["id"] == "local" and _needs_gesture():
        # tv.js keeps the set off until the page sees a real gesture (Chrome blocks sound otherwise).
        # The phone's synthetic clicks are not trusted, so click the TV window with a real X click instead.
        if real_click_tv_app() and label.upper() == "POWER":
            return 200, {"ok": True, "result": "ok-gesture", "tab": tab.get("title", "")}
    kc = KEY_FALLBACK.get(label.upper(), 0)
    js = (
        "(()=>{const want=%s; const b=[...document.querySelectorAll('button')]"
        ".find(x=>x.textContent.replace(/\\s+/g,' ').trim().toUpperCase()===want);"
        " if(b){ b.click(); return 'ok'; }"
        " const kc=%d; if(!kc) return 'button-not-found';"
        " const e=new KeyboardEvent('keydown',{bubbles:true,cancelable:true});"
        " Object.defineProperty(e,'keyCode',{get:()=>kc});"
        " Object.defineProperty(e,'which',{get:()=>kc});"
        " document.dispatchEvent(e); return 'ok-key';})()"
    ) % (json.dumps(label.upper()), kc)
    r = bridge("eval", "id:%s" % tab["id"], js)
    if not r:
        return 500, {"error": "chrome-bridge call failed"}
    out = (r.stdout or "").strip()
    err = (r.stderr or "").strip()
    if r.returncode != 0:
        return 500, {"error": (out + " " + err).strip()[:200]}
    return 200, {"ok": out in ("ok", "ok-key", "ok-gesture"), "result": out, "tab": tab.get("title", "")}


def old_tv_window():
    """Window id of the Old TV app window (tv.js sets the title), or None."""
    try:
        r = subprocess.run(["wmctrl", "-l"], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return None
    for l in (r.stdout or "").splitlines():
        if l.rstrip().endswith(" Old TV"):
            return l.split()[0]
    return None


def tv_app_window():
    """True while the Old TV app window is still on screen."""
    return old_tv_window() is not None


def _needs_gesture():
    """True while the TV page still waits for its first real click or key."""
    try:
        r = LOCAL_TV.run(
            "navigator.userActivation.hasBeenActive ? 'ok' : 'wait'", timeout=4)
    except Exception:
        return False
    return bool(r and r.returncode == 0 and (r.stdout or "").strip() == "wait")


def real_click_tv_app():
    """A real X click on the TV window: the only way to give the page a trusted user gesture."""
    wid = old_tv_window()
    if not wid:
        return False
    try:
        r = subprocess.run(["xdotool", "getwindowgeometry", "--shell", wid],
                           capture_output=True, text=True, timeout=5)
        g = dict(l.split("=", 1) for l in (r.stdout or "").splitlines() if "=" in l)
        w, h = int(g["WIDTH"]), int(g["HEIGHT"])
        subprocess.run(["xdotool", "windowactivate", "--sync", wid], capture_output=True, timeout=5)
        subprocess.run(["xdotool", "mousemove", "--window", wid, str(w // 2), str(h // 2), "click", "1"],
                       capture_output=True, timeout=5)
    except (OSError, KeyError, ValueError, subprocess.SubprocessError):
        return False
    return True


def close_tv():
    """Close the TV app window, or the myretrotvs tab when that is what's open."""
    tab = retro_tab()
    if not tab:
        return 404, {"error": "no TV open"}
    if tab["id"] == "local":
        LOCAL_TV.run("setTimeout(()=>window.close(),200);'closing'", timeout=3)
        for _ in range(16):
            time.sleep(0.25)
            if not tv_app_window():
                return 200, {"ok": True}
        # window.close() can be refused — close the app window by its title instead
        subprocess.run(["wmctrl", "-c", "Old TV"], capture_output=True, timeout=5)
        for _ in range(12):
            time.sleep(0.25)
            if not tv_app_window():
                return 200, {"ok": True}
        return 500, {"error": "could not close the TV window"}
    r = bridge("close", "id:%s" % tab["id"])
    if not r or r.returncode != 0:
        return 500, {"error": ("close failed: " + (((r.stdout or "") + (r.stderr or "")) if r else "bridge"))[:150]}
    return 200, {"ok": True}


VOLUME_STEPS = {"volup": "5%+", "voldown": "5%-"}
VOLUME_OSD_JS = r"""
(()=>{
  const o=document.getElementById('hub-osd'), v=%d, n=Math.round(v/5);
  if(!o||document.querySelector('main').dataset.hubPower!=='on') return;
  const b=document.createElement('b'); b.textContent='VOLUME '+v;
  o.replaceChildren(b,'|'.repeat(n)+'-'.repeat(20-n)); o.classList.add('show');
  clearTimeout(window.__hubVolT); window.__hubVolT=setTimeout(()=>o.classList.remove('show'),2500);
})()
"""


def pc_volume(step):
    """Step the PC's output volume, capped at 100%, and show it on the TV screen if one is open."""
    try:
        for args in (["set-volume", "-l", "1.0", "@DEFAULT_AUDIO_SINK@", step], ["get-volume", "@DEFAULT_AUDIO_SINK@"]):
            r = subprocess.run(["wpctl", *args], capture_output=True, text=True, timeout=5)
            if r.returncode:
                return 503, {"error": "PC sound is off or has no output device"}
        vol = round(float(r.stdout.split()[1]) * 100)
    except (OSError, subprocess.TimeoutExpired, ValueError, IndexError) as e:
        return 500, {"error": "volume: %s" % e}
    tab = retro_tab()
    if tab:
        bridge("eval", "id:%s" % tab["id"], VOLUME_OSD_JS % vol)
    return 200, {"ok": True, "result": "PC volume %d%%%s" % (vol, " (muted)" if "MUTED" in r.stdout else "")}


def x11(*cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


DIM_LEVELS = ("100", "70", "50", "35", "20")


def screen_dim(level=""):
    """Set the brightness of every monitor in percent, or just read it.

    X scales the picture on its way out, over everything including fullscreen video. The monitor's own backlight
    is out of reach (no /sys backlight, DDC needs root). Logging out resets it, so the PC never boots up dark.
    """
    if level and level not in DIM_LEVELS:
        return 400, {"error": "unknown brightness"}

    def read():  # --current: a plain query makes the driver probe the monitors, and the phone asks every 5 s
        return re.findall(r"^(\S+) connected [^\n]*\d+x\d+\+.*?^\tBrightness:\s+([\d.]+)", x11("xrandr", "--current", "--verbose"), re.M | re.S)
    screens = read()
    if level and screens:
        x11("xrandr", "--current", *(a for name, _ in screens for a in ("--output", name, "--brightness", str(int(level) / 100))))
        screens = read()
    if not screens:
        return 503, {"error": "no monitor found"}
    now = round(max(float(b) for _, b in screens) * 100)
    if level and now != int(level):
        return 500, {"error": "the screen stayed at %d%%" % now}
    return 200, {"ok": True, "level": now}


def tv_off(tab, dry=False):
    """Switch a TV off without a sound. The site answers a plain pause with loud static and the next clip."""
    r = tab and bridge("eval", "id:%s" % tab["id"], "document.getElementById('myytplayer').style.visibility")
    if not r or r.stdout.strip() != "visible":
        return False
    if not dry:
        bridge("eval", "id:%s" % tab["id"], "Howler.mute(true)")
        remote_click("POWER", tab)
    return True


SLEEP_UNIT = "tvhub-sleep"


def sleep_ctl(*args):
    return subprocess.run(args, capture_output=True, text=True, timeout=10)


def sleep_running():
    r = sleep_ctl("systemctl", "--user", "is-active", SLEEP_UNIT + ".service")
    return r.stdout.strip() in ("active", "activating")


def sleep_left():
    """Seconds until the sleep sequence fires, 0 when no timer is set."""
    r = sleep_ctl("systemctl", "--user", "list-timers", SLEEP_UNIT + ".timer", "-o", "json")
    timers = json.loads(r.stdout or "[]")
    return max(0, round(timers[0]["next"] / 1e6 - time.time())) if timers and timers[0]["next"] else 0


def sleep_set(minutes, dry):
    """(Re)arm or cancel. systemd owns the timer, so it outlives a hub restart. Returns an error or None."""
    sleep_ctl("systemctl", "--user", "stop", SLEEP_UNIT + ".timer")
    if sleep_left():
        return "could not cancel the running timer"
    if not minutes:
        return None
    r = sleep_ctl(
        "systemd-run", "--user", "--collect", "--unit", SLEEP_UNIT, "--on-active=%dm" % minutes,
        "--timer-property=AccuracySec=1s", "--working-directory=" + ROOT,
        sys.executable, os.path.join(ROOT, "sleep_off.py"), *(["--dry"] if dry else []))
    return r.stderr.strip()[:200] if r.returncode else None


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=ROOT, **kw)

    def log_message(self, *a):
        pass

    def _json(self, code, obj):
        data = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _send(self, code, ctype, data):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-cache" if re.search("html|json|javascript", ctype) or code != 200 else "max-age=86400")
        self.end_headers()
        self.wfile.write(data)

    def _file(self, name):
        p = os.path.join(ROOT, name)
        if not os.path.exists(p):
            return self._json(404, {"error": "not found"})
        self._send(200, "text/html; charset=utf-8", open(p, "rb").read())

    def _refused(self, u):
        raw = (self.headers.get("Host") or "").strip().lower()
        if raw.startswith("["):
            host = raw[1:raw.find("]")] if "]" in raw else raw
        else:
            host = raw.split(":")[0]
        host_ok = (
            host in ("localhost", "127.0.0.1", "::1", _HOSTNAME, _HOSTNAME + ".local")
            or bool(re.match(r"^\d{1,3}(\.\d{1,3}){3}$", host))
            or ":" in host
        )
        if not host_ok:
            return self._json(403, {"error": "bad host"}) or True
        if u.path.startswith("/api/") and self.headers.get("X-Hub") != "1":
            return self._json(403, {"error": "missing X-Hub header"}) or True

        # the TV app itself only runs on this PC: its page takes scripts from the hub
        if (u.path in ("/api/tv", "/api/youtube") or u.path.startswith("/tv")) and self.client_address[0] not in ("127.0.0.1", "::1"):
            return self._json(403, {"error": "the TV app only opens on the PC itself"}) or True
        return False

    def _youtube(self, u, sent=None):
        q = urllib.parse.parse_qs(u.query)
        key = q.get("list", [""])[0]
        try:
            if "related" in q:
                return self._json(200, YOUTUBE.related(q["related"][0]))
            return self._json(200, YOUTUBE.videos(key, sent) if key else YOUTUBE.lists(sent))
        except youtube.NeedPage as e:
            return self._json(200, {"fetch": str(e)})
        except (OSError, ValueError) as e:
            return self._json(502, {"error": str(e)})

    def do_POST(self):
        u = urllib.parse.urlparse(self.path)
        if self._refused(u):
            return
        if u.path == "/api/youtube":
            try:
                sent = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 16 << 20)))
                if sent != {} and not (isinstance(sent["signed_in"], bool) and isinstance(sent["data"], dict)):
                    raise ValueError("not a YouTube page")
            except (ValueError, KeyError, TypeError) as e:
                return self._json(400, {"error": "bad message: %s" % e})
            return self._youtube(u, sent)
        if u.path != "/api/tv":
            return self._json(404, {"error": "not found"})
        try:
            msg = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 1 << 20)))
            if msg.get("hello") and (msg["section"] not in TV_SECTIONS or msg["set"] not in ERAS):
                raise ValueError("unknown section")
            out = LOCAL_TV.poll(msg)
        except (ValueError, KeyError, TypeError, AttributeError) as e:
            return self._json(400, {"error": "bad message: %s" % e})
        self._json(200, out)

    def do_HEAD(self):  # the base class would answer for any file in this folder, without the checks below
        self.send_error(405)

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        if self._refused(u):
            return

        if u.path in ("/api/era", "/api/fullscreen", "/api/view", "/api/remote", "/api/filters", "/api/status", "/api/sleep", "/api/tvoff", "/api/youtube/add"):
            with THREAD_LOCK:
                return self._dispatch(u)
        return self._dispatch(u)

    def _dispatch(self, u):
        if u.path in ("/", "/remote"):
            return self._file("remote.html")

        if u.path.startswith("/tv") and self.headers["Host"] == "127.0.0.1:%d" % PORT:
            # YouTube refuses many clips (error 150) on a bare IP address and plays them on localhost
            self.send_response(302)
            self.send_header("Location", "http://localhost:%d%s" % (PORT, u.path + ("?" + u.query if u.query else "")))
            self.send_header("Content-Length", "0")
            return self.end_headers()

        if u.path in ("/tv", "/tv/"):
            return self._send(200, "text/html; charset=utf-8", b"""<!doctype html><title>Old TV</title><style>html{background:#000}</style>
<script>location.replace('/tv/'+(localStorage.getItem('hubSection')||'80s').replace(/[/]?([?]|$)/,'/$1'))</script>""")

        if u.path in ("/tv/tv.js", "/tv/youtube.js"):
            js = open(os.path.join(ROOT, os.path.basename(u.path)), encoding="utf-8").read()
            return self._send(200, "text/javascript; charset=utf-8",
                              js.replace("__VIEW__", VIEW_JS.replace("__MODE__", '""').strip()).replace("__REMOTE__", "\\nor ".join(remote_addresses())).encode())

        if u.path == "/tv/youtube/":
            era = urllib.parse.parse_qs(u.query).get("set", ["80s"])[0]
            return self._send(*youtube_page(era, self.headers["Host"]))

        if u.path == "/api/youtube":  # not under THREAD_LOCK: a list takes seconds to load and the remote must keep working
            return self._youtube(u)

        if u.path == "/api/youtube/add":
            tab = LOCAL_TV.tab()
            if not tab or tab["section"] != "youtube":
                return self._json(409, {"error": "switch the TV app to YouTube first"})
            try:
                key = youtube.parse_source(urllib.parse.parse_qs(u.query).get("src", [""])[0])
            except ValueError as e:
                return self._json(400, {"error": str(e)})
            r = bridge("eval", "id:local", "hubAddList(%s);1" % json.dumps(key))
            return self._json(200, {"ok": True}) if r and r.returncode == 0 else self._json(500, {"error": "the TV did not answer"})

        if u.path.startswith("/tv/"):
            return self._send(*tv_file(u.path, self.headers["Host"]))

        if u.path == "/api/tvoff":  # used by sleep_off.py, which runs in its own process
            return self._json(200, {"ok": True, "was_on": tv_off(LOCAL_TV.tab(), dry="dry" in u.query)})

        if u.path == "/api/status":
            tab = retro_tab()
            view = None
            if tab:
                r = bridge("eval", "id:%s" % tab["id"], VIEW_JS.replace("__MODE__", json.dumps("")))
                if r and r.returncode == 0:
                    out = (r.stdout or "").strip()
                    try:
                        view = json.loads(out[out.find("{"):])
                    except Exception:
                        pass
            return self._json(200, {"ok": True, "tab": (tab or {}).get("title") or (tab or {}).get("url"), "view": view})

        if u.path == "/api/remote":
            q = urllib.parse.parse_qs(u.query)
            cmd = (q.get("cmd") or [""])[0]
            if cmd in VOLUME_STEPS:
                return self._json(*pc_volume(VOLUME_STEPS[cmd]))
            if cmd == "closetv":
                return self._json(*close_tv())
            label = REMOTE_CMDS.get(cmd)
            if not label:
                return self._json(400, {"error": "unknown cmd"})
            code, obj = remote_click(label)
            return self._json(code, obj)

        if u.path == "/api/dim":
            return self._json(*screen_dim(urllib.parse.parse_qs(u.query).get("level", [""])[0]))

        if u.path == "/api/sleep":
            q = urllib.parse.parse_qs(u.query, keep_blank_values=True)  # or a bare "dry" is dropped and the PC really shuts down
            m = (q.get("min") or [""])[0]
            if m and not re.fullmatch(r"[0-9]{1,3}", m):
                return self._json(400, {"error": "bad minutes"})
            try:
                if m:
                    if sleep_running():
                        return self._json(409, {"error": "too late, the PC is already shutting down"})
                    err = sleep_set(int(m), dry="dry" in q)
                    if err:
                        return self._json(500, {"error": err})
                return self._json(200, {"ok": True, "left": sleep_left(), "running": sleep_running()})
            except (OSError, subprocess.TimeoutExpired, ValueError) as e:
                return self._json(500, {"error": "sleep timer: %s" % e})

        if u.path == "/api/view":
            q = urllib.parse.parse_qs(u.query)
            mode = (q.get("toggle") or [""])[0]
            if mode and mode not in VIEW_MODES:
                return self._json(400, {"error": "unknown toggle"})
            tab = retro_tab()
            if not tab:
                return self._json(404, {"error": "no myretrotvs tab open in Chrome"})
            js = VIEW_JS.replace("__MODE__", json.dumps(mode))
            r = bridge("eval", "id:%s" % tab["id"], js)
            if not r:
                return self._json(500, {"error": "chrome-bridge call failed"})
            out = (r.stdout or "").strip()
            if r.returncode != 0:
                return self._json(500, {"error": ((out + " " + (r.stderr or "")).strip())[:200]})
            try:
                return self._json(200, json.loads(out[out.find("{"):]))
            except Exception:
                return self._json(500, {"error": "bad response: " + out[:200]})

        if u.path == "/api/fullscreen":
            q = urllib.parse.parse_qs(u.query)
            tab = retro_tab()
            if not tab:
                return self._json(404, {"error": "no myretrotvs tab open in Chrome"})
            tid = "id:%s" % tab["id"]

            def read_state():
                if tab["id"] == "local":  # only the window manager knows: the page sees no Fullscreen API here
                    win = re.search(r"^(\S+) .* Old TV$", x11("wmctrl", "-l"), re.M)
                    return "fullscreen" if win and "FULLSCREEN" in x11("xprop", "-id", win[1], "_NET_WM_STATE") else "normal"
                r = bridge(
                    "eval",
                    tid,
                    "(document.fullscreenElement || document.documentElement.getAttribute('data-hub-fs-state') === 'fullscreen') ? 'fullscreen' : 'normal'",
                )
                out = ((r.stdout or "") if r else "").strip()
                return "fullscreen" if "fullscreen" in out else "normal"

            if q.get("state"):
                return self._json(200, {"fullscreen": read_state() == "fullscreen"})

            cur = read_state()
            nxt = "normal" if cur == "fullscreen" else "fullscreen"

            if tab["id"] == "local":
                x11("wmctrl", "-F", "-r", "Old TV", "-b", "toggle,fullscreen")
                time.sleep(0.8)
                now = read_state()
                return self._json(200, {"fullscreen": now == "fullscreen", **({} if now == nxt else {
                    "error": "press F on the PC, or open the TV as an app window (start.sh tv)"})})

            # 1) extension route: chrome.windows.update (no user gesture needed)
            bridge(
                "eval",
                tid,
                "(()=>{document.documentElement.setAttribute('data-hub-fs', %s); return 'req'})()"
                % json.dumps(nxt + ":" + str(time.time())),
            )
            time.sleep(0.8)
            if read_state() == nxt:
                bridge("eval", tid, VIEW_JS.replace("__MODE__", json.dumps("")))
                return self._json(200, {"fullscreen": nxt == "fullscreen", "via": "extension"})

            # 2) fallback: Fullscreen API via a real click (extension not loaded)
            r = bridge("eval", tid, "String(!!document.fullscreenElement)")
            is_fs = bool(r and r.returncode == 0 and "true" in (r.stdout or "").lower())
            if is_fs:
                bridge("eval", tid, "document.exitFullscreen && document.exitFullscreen().catch(()=>{}); 'exiting'")
                time.sleep(0.5)
            elif nxt == "normal":
                return self._json(200, {"fullscreen": read_state() == "fullscreen", "error": "window fullscreen is managed outside the page — press F11 or Esc to exit"})
            else:
                bridge(
                    "eval",
                    tid,
                    "(()=>{window.__hubFsErr=null; window.__hubFs=function(){const el=document.documentElement;"
                    " if(el.requestFullscreen) el.requestFullscreen().catch(e=>window.__hubFsErr=e.name+': '+e.message);};"
                    " document.addEventListener('click', window.__hubFs, {once:true, capture:true}); return 'armed'})()",
                )
                rp = bridge(
                    "eval",
                    tid,
                    "(()=>{for(let y=6;y<70;y+=8){for(let x=6;x<400;x+=40){"
                    " const e=document.elementFromPoint(x,y);"
                    " if(e&&e.tagName!=='IFRAME') return x+','+y;}} return '15,10';})()",
                )
                pt = ((rp.stdout or "") if rp else "").strip()
                if not re.match(r"^\d+,\d+$", pt):
                    pt = "15,10"
                r = bridge("click", tid, "--at", pt, "--trusted")
                if not r or r.returncode != 0:
                    bridge(
                        "eval",
                        tid,
                        "(()=>{if(window.__hubFs) document.removeEventListener('click', window.__hubFs, true); return 'disarmed'})()",
                    )
                    return self._json(409, {
                        "fullscreen": False,
                        "error": "Brave is behind another window — bring it to the front, then try again"
                        if r and "behind another app" in (r.stdout or "") + (r.stderr or "")
                        else "Load the retro-fix extension in Brave (brave://extensions → Load unpacked → ~/tv-hub/retro-fix) or press F11",
                    })
                time.sleep(0.9)
                r = bridge("eval", tid, "String(window.__hubFsErr||'')")
                fs_err = ((r.stdout or "") if r else "").strip()
                if fs_err:
                    return self._json(200, {"fullscreen": False, "error": fs_err})
            bridge("eval", tid, VIEW_JS.replace("__MODE__", json.dumps("")))
            return self._json(200, {"fullscreen": read_state() == "fullscreen"})

        if u.path == "/api/era":
            q = urllib.parse.parse_qs(u.query)
            era = (q.get("set") or [""])[0]
            if era and era not in TV_SECTIONS:
                return self._json(400, {"error": "unknown era"})
            tab = retro_tab()
            if not tab and era:
                tab = start_tv_app()
            if not tab:
                return self._json(404, {"error": "no TV open", "set": LOCAL_TV.info.get("set")})
            if era == "youtube" and tab["id"] != "local":
                tab = start_tv_app()
                if not tab or tab["id"] != "local":
                    return self._json(502, {"error": "YouTube needs the TV app, and it did not start"})
            tid = "id:%s" % tab["id"]
            m = re.match(r"https?://([0-9]{2}s)\.myretrotvs\.com", tab.get("url", ""))
            cur_era = tab.get("section") or (m.group(1) if m else None)
            if not era:
                return self._json(200, {"era": cur_era, "eras": ERAS, "set": tab.get("set", cur_era)})
            if era == cur_era:
                return self._json(200, {"ok": True, "era": era})
            r = bridge("eval", tid, "localStorage.getItem('hubHideState')||''")
            state = ((r.stdout or "") if r else "").strip()
            bridge("eval", tid, "document.fullscreenElement && document.exitFullscreen && document.exitFullscreen().catch(()=>{}); 'x'")
            rn = bridge("nav", tid, "https://%s.myretrotvs.com/" % era)
            if rn is None or rn.returncode != 0:
                return self._json(500, {"error": "navigation failed: " + (((rn.stdout or "") + (rn.stderr or "")) if rn else "bridge")[:150]})
            ready = False
            for _ in range(24):
                rr = bridge("eval", tid, "document.readyState==='complete' && !!document.querySelector('main') ? '1' : ''")
                if rr and "1" in (rr.stdout or ""):
                    ready = True
                    break
                time.sleep(0.25)
            if state:
                bridge("eval", tid, "(()=>{try{localStorage.setItem('hubHideState', %s)}catch(e){} return 'ok'})()" % json.dumps(state))
            else:
                bridge("eval", tid, "(()=>{try{localStorage.removeItem('hubHideState')}catch(e){} return 'ok'})()")
            bridge("eval", tid, VIEW_JS.replace("__MODE__", json.dumps("")))
            time.sleep(1.2)
            bridge("eval", tid, VIEW_JS.replace("__MODE__", json.dumps("")))
            for _ in range(12):
                r = bridge("eval", tid, "(()=>{const l=document.getElementById('lcdbar'); return l?l.textContent:''})()")
                lcd = ((r.stdout or "") if r else "").lower()
                if "power button" in lcd:
                    remote_click("POWER")
                    time.sleep(0.5)
                    bridge("eval", tid, VIEW_JS.replace("__MODE__", json.dumps("")))
                    break
                if lcd.strip():
                    break
                time.sleep(0.4)
            return self._json(200, {"ok": True, "era": era, "ready": ready})

        if u.path == "/api/filters":
            q = urllib.parse.parse_qs(u.query)
            tab = retro_tab()
            if not tab:
                return self._json(404, {"error": "no myretrotvs tab open in Chrome"})
            toggle = (q.get("toggle") or [""])[0]
            year = (q.get("year") or [""])[0]
            if toggle:
                if not re.match(r"^box_[a-z]$", toggle):
                    return self._json(400, {"error": "bad category id"})
                js = (
                    "(()=>{const i=document.getElementById(%s);"
                    " if(!i) return 'not-found'; i.click(); return 'ok'})()"
                ) % json.dumps(toggle)
                r = bridge("eval", "id:%s" % tab["id"], js)
                if not r or r.returncode != 0:
                    return self._json(500, {"error": "toggle failed: " + ((r.stdout or r.stderr or "") if r else "bridge")[:150]})
                if (r.stdout or "").strip() == "not-found":
                    return self._json(404, {"error": "category not found"})
            if year:
                js = (
                    "(()=>{const y=[...document.getElementById('yearbar').children]"
                    ".find(c=>c.textContent.trim()===%s); if(!y) return 'not-found'; y.click(); return 'ok'})()"
                ) % json.dumps(year)
                r = bridge("eval", "id:%s" % tab["id"], js)
                if not r or r.returncode != 0:
                    return self._json(500, {"error": "year switch failed: " + ((r.stdout or r.stderr or "") if r else "bridge")[:150]})
                if (r.stdout or "").strip() == "not-found":
                    return self._json(404, {"error": "year not found"})
            r = bridge("eval", "id:%s" % tab["id"], FILTERS_READ_JS)
            out = ((r.stdout or "") if r else "").strip()
            try:
                return self._json(200, json.loads(out[out.find("{"):]))
            except Exception:
                return self._json(500, {"error": "bad response: " + out[:200]})

        return self._json(404, {"error": "not found"})


class Hub(http.server.ThreadingHTTPServer):
    """Listens on IPv4 and IPv6. The PC's .local name gives phones both, and one that picks IPv6 must get an answer."""
    address_family = socket.AF_INET6

    def server_bind(self):
        self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
        super().server_bind()

    def get_request(self):
        conn, addr = super().get_request()
        return conn, (addr[0].removeprefix("::ffff:"), *addr[1:])  # IPv4 callers look like ::ffff:192.168.1.5

    def verify_request(self, request, client_address):
        # A home's IPv6 addresses can be open to the whole internet and the remote has no password: same network only.
        caller = ipaddress.ip_address(client_address[0])
        return caller.version == 4 or not caller.is_global or caller in ipaddress.ip_network((request.getsockname()[0], 64), strict=False)


if __name__ == "__main__":
    print("TV Hub on http://127.0.0.1:%d  (phone remote: http://%s)" % (PORT, " or http://".join(remote_addresses())))
    try:
        hub = Hub(("::", PORT), Handler)
    except OSError:  # a PC with IPv6 switched off
        hub = http.server.ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    hub.serve_forever()
