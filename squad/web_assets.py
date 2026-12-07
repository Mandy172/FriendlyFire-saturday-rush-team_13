"""The on-screen story's stylesheet and script (inline: no external files)."""

STORY_CSS = """
*{box-sizing:border-box;margin:0;padding:0}
html,body{background:transparent;font-family:'Poppins',system-ui,sans-serif;color:#131313;-webkit-font-smoothing:antialiased}
html,body{overflow:hidden}
.wrap{display:flex;justify-content:center;padding:8px 12px 24px}
.frame{position:relative;width:min(428px,calc(100vw - 24px));aspect-ratio:9/16;flex:none;
  border-radius:28px;overflow:hidden;background:#131313;box-shadow:0 6px 12px -2px rgba(19,19,19,.3),0 0 0 2px #131313;
  container-type:inline-size;user-select:none;-webkit-tap-highlight-color:transparent;cursor:pointer}
.grain{position:absolute;inset:0;width:100%;height:100%;pointer-events:none;opacity:.12;mix-blend-mode:overlay;z-index:5}
.bars{position:absolute;top:10px;left:12px;right:12px;display:flex;gap:4px;z-index:6}
.bars span{flex:1;height:3px;border-radius:3px;background:rgba(254,244,219,.35);overflow:hidden}
.bars i{display:block;height:100%;width:0;background:#FEF4DB}
.bars span.done i{width:100%}
.bars span.now i{width:100%;animation:fill .6s ease-out}
@keyframes fill{from{width:0}to{width:100%}}
.top{position:absolute;top:20px;left:12px;right:12px;display:flex;justify-content:space-between;gap:6px;z-index:6;
  font:700 max(12px,3.2cqw)/1 'Poppins';letter-spacing:.03em;color:#FEF4DB;white-space:nowrap}
.top span{background:rgba(19,19,19,.62);padding:.35em .6em;border-radius:99px}
.page{position:absolute;inset:0;display:none;flex-direction:column;padding:max(15cqw,54px) 7cqw 18cqw}
.page.active{display:flex}
.page .rise{opacity:0;transform:translateY(14px)}
.page.active .rise{animation:rise .65s cubic-bezier(.2,.8,.2,1) both;animation-delay:calc(var(--i,0)*90ms)}
@keyframes rise{from{opacity:0;transform:translateY(18px) scale(.98)}to{opacity:1;transform:none}}
.kicker{font:700 max(12px,3.4cqw)/1.2 'Poppins';letter-spacing:.12em;text-transform:uppercase}
.h1{font:800 13cqw/1.02 'Poppins';letter-spacing:-.02em}
.h2{font:800 10cqw/1.05 'Poppins';letter-spacing:-.02em}
.big{font:800 16cqw/1 'Poppins';letter-spacing:-.03em}
.mid{font:700 6.2cqw/1.15 'Poppins'}
.small{font:500 max(12px,3.6cqw)/1.35 'Poppins'}
.glass{background:rgba(254,244,219,.14);border:1px solid rgba(254,244,219,.38);border-radius:22px;padding:5cqw;
  backdrop-filter:blur(14px) saturate(1.2);-webkit-backdrop-filter:blur(14px) saturate(1.2);
  box-shadow:inset 0 1px 0 rgba(255,255,255,.25)}
.solid{background:#FEF4DB;border:2px solid #131313;border-radius:22px;padding:5cqw;box-shadow:6px 6px 0 #131313}
.cream{color:#FEF4DB}.yellow{color:#F4B300}.red{color:#A8442F}.ink{color:#131313}
.gap>*+*{margin-top:3.4cqw}
.p1{background:radial-gradient(120% 70% at 85% 10%,rgba(254,244,219,.55),transparent 60%),linear-gradient(165deg,#F4B300 0%,#F08A2A 48%,#EA4839 100%)}
.p2{background:#131313;padding:0}
.p2 .art{position:absolute;inset:0 0 34% 0;width:100%;height:66%}
.p2 .shade{position:absolute;inset:0;background:linear-gradient(180deg,rgba(19,19,19,0) 40%,rgba(19,19,19,.85) 66%,#131313 80%)}
.p2 .content{position:absolute;left:7cqw;right:7cqw;bottom:18cqw}
.p3{background:radial-gradient(90% 60% at 100% 0%,rgba(244,179,0,.55),transparent 60%),linear-gradient(180deg,#FEF4DB,#FFE6A3)}
.p4{background:radial-gradient(80% 50% at 90% 15%,rgba(234,72,57,.75),transparent 60%),radial-gradient(70% 40% at 0% 95%,rgba(244,179,0,.45),transparent 60%),#131313}
.p5{background:radial-gradient(80% 60% at 50% 40%,rgba(244,179,0,.45),transparent 65%),linear-gradient(170deg,#EA4839,#7A1E16 70%,#131313)}
.p6{background:radial-gradient(90% 60% at 10% 0%,rgba(234,72,57,.35),transparent 60%),linear-gradient(180deg,#FEF4DB,#F4B300)}
.label{position:absolute;right:4cqw;top:28%;font:600 max(12px,2.6cqw)/1 'Poppins';background:rgba(254,244,219,.85);color:#131313;
  padding:1.4cqw 2.4cqw;border-radius:99px}
.row{display:flex;justify-content:space-between;align-items:baseline;gap:3cqw}
.meter .row{margin-bottom:1.4cqw}
.meter .track{height:2.8cqw;border-radius:99px;background:rgba(254,244,219,.18);overflow:hidden}
.meter .track i{display:block;height:100%;width:0;border-radius:99px;background:linear-gradient(90deg,#F4B300,#EA4839);
  box-shadow:0 0 14px rgba(244,179,0,.6);transition:width 1s cubic-bezier(.2,.8,.2,1);transition-delay:calc(var(--i,0)*120ms)}
.page.active .meter .track i{width:var(--v)}
.disc{width:46cqw;height:46cqw;margin:2cqw auto 4cqw;border-radius:50%;
  background:repeating-radial-gradient(circle,#131313 0 2px,#262626 2px 4px);box-shadow:0 0 0 3px #FEF4DB,0 20px 60px rgba(244,179,0,.45);
  display:flex;align-items:center;justify-content:center}
.disc b{width:16cqw;height:16cqw;border-radius:50%;background:radial-gradient(circle,#FEF4DB 0 14%,#F4B300 15% 100%)}
.page.active .disc{animation:spin 9s linear infinite}
@keyframes spin{to{transform:rotate(360deg)}}
.btns{display:flex;flex-wrap:wrap;gap:2.4cqw}
.btn{display:inline-flex;align-items:center;justify-content:center;gap:1.6cqw;font:700 max(12px,3.8cqw)/1 'Poppins';text-decoration:none;
  color:#131313;background:#FEF4DB;border:2px solid #131313;border-radius:14px;padding:3.2cqw 4cqw;box-shadow:4px 4px 0 #131313;
  cursor:pointer;transition:transform .08s,box-shadow .08s}
.btn:active{transform:translate(3px,3px);box-shadow:1px 1px 0 #131313}
.btn.primary{background:#A8442F;color:#FFFFFF;width:100%;font-size:5cqw;padding:4.2cqw}
.btn.half{flex:1 1 40%}
.btn.dark{background:#131313;color:#FEF4DB;border-color:#131313;box-shadow:4px 4px 0 #EA4839}
.note{font:500 max(12px,3.2cqw)/1.35 'Poppins';color:#131313}
.status{font:600 max(12px,3.2cqw)/1.3 'Poppins';min-height:4cqw}
.foot{position:absolute;left:0;right:0;bottom:4.2cqw;text-align:center;font:600 max(12px,2.8cqw)/1 'Poppins';letter-spacing:.04em;z-index:4}
.nav{position:absolute;left:5cqw;right:5cqw;bottom:9cqw;display:flex;justify-content:space-between;z-index:6;pointer-events:none}
.nav button{pointer-events:auto;font:700 max(12px,3.2cqw)/1 'Poppins';color:#FEF4DB;background:rgba(19,19,19,.7);border:1px solid rgba(254,244,219,.45);
  border-radius:99px;padding:2cqw 4.4cqw;backdrop-filter:blur(8px);-webkit-backdrop-filter:blur(8px);cursor:pointer}
.nav button[disabled]{opacity:.45}
.nav button:focus-visible,.btn:focus-visible{outline:3px solid #131313;box-shadow:0 0 0 6px #F4B300}
textarea.copy{position:absolute;left:-9999px;top:0;width:1px;height:1px}
@media (prefers-reduced-motion: reduce){
  *,*::before,*::after{animation:none!important;transition:none!important}
  .page .rise{opacity:1;transform:none}
}
"""



STORY_CSS += ".sr{position:absolute;width:1px;height:1px;margin:-1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}"



STORY_JS = r"""
(function(){
  const data = JSON.parse(document.getElementById('ss-data').textContent);
  const frame = document.querySelector('.frame');
  const pages = Array.from(document.querySelectorAll('.page'));
  const bars = Array.from(document.querySelectorAll('.bars span'));
  const back = document.getElementById('ss-back'), next = document.getElementById('ss-next');
  const status = document.getElementById('ss-status');
  const reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  let current = Math.min(Math.max(data.start || 0, 0), pages.length - 1);

  // ---- size: 9:16 card, min(78vh, 760px) tall on desktop, full width under 600px (vh/vw of the app page) ----
  const L = data.layout;
  function fit(){
    let vw = window.innerWidth, vh = window.innerHeight;
    try { if (window.parent && window.parent !== window) { vw = window.parent.innerWidth; vh = window.parent.innerHeight; } } catch (e) {}
    const avail = Math.max(document.documentElement.clientWidth - 2 * L.padX, 160);
    const w = vw < L.narrow ? avail : Math.min(Math.min(L.vh * vh, L.maxH) * 9 / 16, avail);
    const h = w * 16 / 9;
    frame.style.width = w.toFixed(1) + 'px';
    frame.style.height = h.toFixed(1) + 'px';
    try { if (window.frameElement) window.frameElement.style.height = Math.ceil(h + L.padTop + L.padBottom) + 'px'; } catch (e) {}
  }
  fit();
  window.addEventListener('resize', fit);
  try {
    const P = window.parent;
    if (P && P !== window) { P.addEventListener('resize', fit); window.addEventListener('pagehide', () => P.removeEventListener('resize', fit)); }
  } catch (e) {}
  const fmt = n => Math.round(n).toLocaleString('en-US');

  function countUp(page){
    page.querySelectorAll('[data-count]').forEach(el => {
      const end = Number(el.dataset.count), pre = el.dataset.prefix || '', post = el.dataset.suffix || '';
      if (reduce) { el.textContent = pre + fmt(end) + post; return; }
      const t0 = performance.now(), dur = 900;
      (function step(t){
        const k = Math.min((t - t0) / dur, 1), e = 1 - Math.pow(1 - k, 3);
        el.textContent = pre + fmt(end * e) + post;
        if (k < 1) requestAnimationFrame(step);
      })(t0);
    });
  }
  function show(i){
    current = Math.min(Math.max(i, 0), pages.length - 1);
    pages.forEach((p, n) => {
      p.classList.toggle('active', n === current);
      // Only the visible page is read out and reachable with Tab.
      p.setAttribute('aria-hidden', n === current ? 'false' : 'true');
      if (n === current) p.removeAttribute('inert'); else p.setAttribute('inert', '');
    });
    const live = document.getElementById('ss-page');
    if (live) live.textContent = 'Page ' + (current + 1) + ' of ' + pages.length;
    bars.forEach((b, n) => { b.classList.toggle('done', n < current); b.classList.toggle('now', n === current); });
    back.disabled = current === 0; next.disabled = current === pages.length - 1;
    countUp(pages[current]);
  }
  frame.addEventListener('click', ev => {
    if (ev.target.closest('a,button,textarea')) return;
    const r = frame.getBoundingClientRect();
    show(current + ((ev.clientX - r.left) < r.width * 0.35 ? -1 : 1));
  });
  back.addEventListener('click', () => show(current - 1));
  next.addEventListener('click', () => show(current + 1));
  document.addEventListener('keydown', ev => {
    if (ev.key === 'ArrowRight') show(current + 1);
    if (ev.key === 'ArrowLeft') show(current - 1);
  });

  // ---- sharing ----
  // The story runs in a same-origin iframe without the web-share permission, so the parent page's share sheet
  // is tried first, then this frame's, then text-only sharing, then a download.
  function hosts(){ const out = []; try { if (window.parent && window.parent !== window && window.parent.navigator) out.push(window.parent); } catch (e) {} out.push(window); return out; }
  function pngFile(win){
    const bin = atob(data.png), bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
    const W = win || window;
    return new W.File([new W.Blob([bytes], {type: 'image/png'})], 'squad-card.png', {type: 'image/png'});
  }
  function say(text){ status.textContent = text; }
  function download(){
    const a = document.createElement('a');
    a.href = 'data:image/png;base64,' + data.png; a.download = 'squad-card.png';
    document.body.appendChild(a); a.click(); a.remove();
  }
  document.getElementById('ss-share').addEventListener('click', async () => {
    for (const w of hosts()) {
      try {
        const nav = w.navigator, file = pngFile(w);
        if (nav.canShare && nav.share && nav.canShare({files: [file]})) {
          await nav.share({files: [file], title: 'Squad Story', text: data.text}); say('Shared.'); return;
        }
      } catch (e) { if (e && e.name === 'AbortError') return; }
    }
    for (const w of hosts()) {
      try {
        if (w.navigator.share) { await w.navigator.share({title: 'Squad Story', text: data.text, url: data.url}); say('Shared the plan text. Download the image to add it.'); return; }
      } catch (e) { if (e && e.name === 'AbortError') return; }
    }
    download(); say('Sharing is not available here, so the image was downloaded. Post it from your gallery.');
  });
  document.getElementById('ss-download').addEventListener('click', ev => { ev.preventDefault(); download(); say('Image downloaded.'); });
  document.getElementById('ss-copy').addEventListener('click', async () => {
    try { await navigator.clipboard.writeText(data.text); say('Plan text copied.'); return; } catch (e) {}
    const t = document.getElementById('ss-copytext'); t.value = data.text; t.select();
    try { document.execCommand('copy'); say('Plan text copied.'); } catch (e) { say('Copy is blocked here. Use the WhatsApp button instead.'); }
  });
  show(current);
})();
"""
