/* Call-style voice panel: a bidirectional Streamlit component in plain JS (no library, no build step, no CDN).
 *
 * Python -> JS (render args): names, the last transcript (heard), the assistant's reply text and its mp3 (base64),
 *   plus ids that say which recording they belong to.
 * JS -> Python (component value): {id, wav, seconds} once the customer stops talking. The WAV is 16 kHz mono PCM.
 *
 * One AudioContext is created and resumed inside the first mic click, so later replies can play by themselves.
 * Mic level -> left ring, reply audio level -> right ring, both through AnalyserNodes.
 */
(() => {
  "use strict";

  // ---------- Streamlit component protocol ----------
  const post = (type, extra) =>
    window.parent.postMessage(Object.assign({ isStreamlitMessage: true, type: type }, extra || {}), "*");
  const setValue = (value) => post("streamlit:setComponentValue", { value: value, dataType: "json" });
  let lastHeight = -1;
  const syncHeight = () => {
    const h = Math.ceil(document.body.getBoundingClientRect().height);
    if (h !== lastHeight) { lastHeight = h; post("streamlit:setFrameHeight", { height: h }); }
  };

  // ---------- tuning ----------
  const TARGET_RATE = 16000;     // what we send to Gemini
  const SPEECH_RMS = 0.02;       // louder than this counts as speech
  const QUIET_RMS = 0.012;       // quieter than this (or 12% of the loudest moment) counts as a pause
  const END_PAUSE_MS = 1800;     // send after this long a pause, once speech was heard
  const NO_SPEECH_MS = 8000;     // give up if nothing was said for this long
  const MAX_MS = 30000;          // longest recording
  const REPLY_TIMEOUT_MS = 120000;
  const MIC_WAIT_MS = 60000;     // time allowed for the browser's "allow microphone?" prompt

  const TEXT = {
    unsupported: "Voice isn't available in this browser. You can still type your message below.",
    noSpeech: "I didn't hear anything. Tap the mic and try again, or type below.",
    slow: "Sorry, that took too long. Please try again, or type your message below.",
    blocked: "Your browser blocked the sound. Tap “Play the reply”, or read it here.",
    listening: "Listening… I'll send it when you pause, or tap to send.",
    starting: "Your browser may ask to use your microphone: choose Allow. (Tap the button again to cancel.)",
    permission: "The first time, your browser asks to use your microphone. Choose Allow to talk.",
    blocked_mic: "Microphone access is blocked. To talk, allow the microphone for this site in your browser's address bar, then tap the mic again. You can also type your message below.",
    micSlow: "The microphone didn't start. Please try again, or type your message below.",
  };

  const $ = (id) => document.getElementById(id);
  const el = {
    call: $("call"), pill: $("state-pill"), you: $("you"), bot: $("bot"),
    youName: $("you-name"), youInitials: $("you-initials"), botName: $("bot-name"),
    heard: $("heard"), hint: $("heard-hint"), reply: $("reply"),
    mic: $("mic"), micLabel: $("mic-label"), replay: $("replay"), status: $("status"), consent: $("consent"),
    audio: $("voice"),
  };

  const supported = !!(navigator.mediaDevices && navigator.mediaDevices.getUserMedia &&
    (window.AudioContext || window.webkitAudioContext) && window.isSecureContext !== false);

  // ---------- state ----------
  let args = {};
  let phase = "idle";            // idle | starting | listening | thinking | speaking
  let ctx = null, micAnalyser = null, botAnalyser = null, mute = null, unlocked = false;
  let rec = null;                // the recording in progress
  let pendingId = "";            // id of the recording Python is working on
  let pendingTimer = 0;
  let playback = null;           // {time(), duration(), stop()}
  let words = [], shownWords = 0;
  let lastReply = null;          // {text, audio} kept for the "Play the reply" fallback
  let raf = 0, timerId = 0, startAttempt = 0;
  const level = { you: 0, bot: 0 };
  const sampleBuf = new Float32Array(2048);

  // ---------- small helpers ----------
  const initials = (name) => {
    const parts = String(name || "").trim().split(/\s+/).filter(Boolean);
    return ((parts[0] || "?")[0] + (parts.length > 1 ? parts[parts.length - 1][0] : "")).toUpperCase();
  };
  const placeholder = (node, text) => {
    node.replaceChildren();
    const span = document.createElement("span");
    span.className = "placeholder";
    span.textContent = text;
    node.appendChild(span);
  };
  const dots = (node) => {
    node.replaceChildren();
    const d = document.createElement("span");
    d.className = "dots";
    d.setAttribute("aria-label", "Thinking");
    d.append(document.createElement("i"), document.createElement("i"), document.createElement("i"));
    node.appendChild(d);
  };
  const setStatus = (text, kind) => {
    el.status.textContent = text || "";
    el.status.className = "status" + (kind ? " " + kind : "");
    syncHeight();
  };
  const rmsOf = (data) => {
    let sum = 0;
    for (let i = 0; i < data.length; i++) sum += data[i] * data[i];
    return Math.sqrt(sum / (data.length || 1));
  };
  const analyserRms = (analyser) => { analyser.getFloatTimeDomainData(sampleBuf); return rmsOf(sampleBuf); };
  const toLevel = (rms) => Math.min(1, Math.sqrt(Math.min(1, rms * 6)));
  const timeout = (promise, ms, name) => Promise.race([promise,
    new Promise((resolve, reject) => setTimeout(() => reject(Object.assign(new Error(name), { name: name })), ms))]);

  function setPhase(next) {
    phase = next;
    el.call.dataset.phase = next;
    el.pill.textContent = { idle: el.call.dataset.mic === "blocked" ? "Mic blocked" : "Ready", starting: "Asking for mic",
      listening: "Recording", thinking: "Thinking", speaking: "Speaking" }[next];
    // Screen readers: the button says what it will do, and whether recording is on.
    el.mic.setAttribute("aria-pressed", next === "listening" ? "true" : "false");
    el.mic.setAttribute("aria-label", next === "listening" ? "Stop recording and send" : next === "starting"
      ? "Cancel starting the microphone" : next === "thinking" ? "Thinking, please wait" : "Start recording your voice");
    el.you.classList.toggle("live", next === "listening");
    el.bot.classList.toggle("live", next === "speaking");
    el.bot.classList.toggle("thinking", next === "thinking");
    el.mic.disabled = !supported || next === "thinking";
    el.micLabel.textContent = next === "listening" ? "Tap to send" : next === "thinking" ? "Thinking…" : "Tap to talk";
    if (next === "listening" || next === "speaking") startLoop();
    syncHeight();
  }

  // ---------- audio graph: created inside the first mic click ----------
  function ensureAudio() {
    if (!ctx) {
      const AC = window.AudioContext || window.webkitAudioContext;
      ctx = new AC();
      micAnalyser = ctx.createAnalyser();
      micAnalyser.fftSize = 2048;
      botAnalyser = ctx.createAnalyser();
      botAnalyser.fftSize = 2048;
      botAnalyser.connect(ctx.destination);
      mute = ctx.createGain();            // the recorder must reach the destination to run, but silently
      mute.gain.value = 0;
      mute.connect(ctx.destination);
      ctx.createMediaElementSource(el.audio).connect(botAnalyser);
    }
    if (ctx.state !== "running") ctx.resume().catch(() => {});
    if (!unlocked) {                      // play a tiny silent clip now, inside the click, so replies may autoplay
      unlocked = true;
      el.audio.src = URL.createObjectURL(new Blob([encodeWav(new Float32Array(800), TARGET_RATE)], { type: "audio/wav" }));
      const p = el.audio.play();
      if (p && p.catch) p.catch(() => {});
    }
  }

  // ---------- level animation (one loop for both rings and the caption reveal) ----------
  function startLoop() { if (!raf) raf = requestAnimationFrame(tick); }
  function tick() {
    raf = 0;
    const you = rec && micAnalyser ? analyserRms(micAnalyser) : 0;
    const bot = playback && botAnalyser ? analyserRms(botAnalyser) : 0;
    level.you += (toLevel(you) - level.you) * (toLevel(you) > level.you ? 0.45 : 0.15);
    level.bot += (toLevel(bot) - level.bot) * (toLevel(bot) > level.bot ? 0.45 : 0.15);
    el.you.style.setProperty("--s", (1 + 0.32 * level.you).toFixed(3));
    el.bot.style.setProperty("--s", (1 + 0.32 * level.bot).toFixed(3));
    if (playback) reveal(false);
    if (rec || playback || level.you > 0.01 || level.bot > 0.01) raf = requestAnimationFrame(tick);
  }

  // ---------- recording ----------
  function micError(e) {
    const name = e && e.name;
    if (name === "NotAllowedError" || name === "SecurityError" || name === "PermissionDeniedError") {
      el.call.dataset.mic = "blocked";
      return TEXT.blocked_mic;
    }
    if (name === "NotFoundError" || name === "DevicesNotFoundError" || name === "OverconstrainedError")
      return "No microphone was found. You can type your message below.";
    if (name === "NotReadableError")
      return "The microphone is busy in another app. Close it and try again, or type below.";
    return "The microphone couldn't start. Please try again, or type your message below.";
  }

  async function startListening() {
    setStatus("");
    el.replay.hidden = true;
    if (!supported) { setStatus(TEXT.unsupported, "warn"); return; }
    try { ensureAudio(); } catch (e) { setStatus(TEXT.unsupported, "warn"); return; }
    const attempt = ++startAttempt;
    setPhase("starting");
    setStatus(TEXT.starting);
    const asked = navigator.mediaDevices.getUserMedia({
      audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
    });
    let stream;
    try {
      stream = await timeout(asked, MIC_WAIT_MS, "MicTimeout");
      if (ctx.state !== "running") await timeout(ctx.resume(), 3000, "AudioTimeout");
      if (ctx.state !== "running") throw Object.assign(new Error("audio"), { name: "AudioTimeout" });
    } catch (e) {
      asked.then((late) => late.getTracks().forEach((t) => t.stop()), () => {});  // never leave the mic on
      if (attempt !== startAttempt) return;                                      // cancelled meanwhile
      setPhase("idle");
      setStatus(e.name === "MicTimeout" || e.name === "AudioTimeout" ? TEXT.micSlow : micError(e), "warn");
      return;
    }
    if (attempt !== startAttempt) { stream.getTracks().forEach((t) => t.stop()); return; }  // tapped to cancel
    const source = ctx.createMediaStreamSource(stream);
    const proc = ctx.createScriptProcessor(4096, 1, 1);
    const r = { stream: stream, source: source, proc: proc, chunks: [], length: 0, start: performance.now(),
      peak: 0, heard: false, quietSince: 0, maxTimer: 0 };
    proc.onaudioprocess = (event) => {
      if (rec !== r) return;
      const data = new Float32Array(event.inputBuffer.getChannelData(0));
      r.chunks.push(data);
      r.length += data.length;
      // Voice activity: send after a pause once speech was heard; give up if nothing is said.
      const now = performance.now();
      const loud = rmsOf(data);
      if (loud > r.peak) r.peak = loud;
      if (loud > SPEECH_RMS) { r.heard = true; r.quietSince = 0; }
      else if (r.heard && loud < Math.max(QUIET_RMS, r.peak * 0.12)) {
        if (!r.quietSince) r.quietSince = now;
        else if (now - r.quietSince > END_PAUSE_MS) setTimeout(() => stopListening("pause"), 0);
      } else r.quietSince = 0;
      if (!r.heard && now - r.start > NO_SPEECH_MS) setTimeout(() => stopListening("silence"), 0);
    };
    source.connect(micAnalyser);
    source.connect(proc);
    proc.connect(mute);
    r.maxTimer = setTimeout(() => stopListening("max"), MAX_MS);
    rec = r;
    delete el.call.dataset.mic;
    setPhase("listening");
    setStatus(TEXT.listening);
    placeholder(el.heard, "Listening…");
    el.hint.hidden = true;
    clearInterval(timerId);
    timerId = setInterval(() => {
      if (rec !== r) return;
      const s = Math.floor((performance.now() - r.start) / 1000);
      el.micLabel.textContent = "Tap to send · " + Math.floor(s / 60) + ":" + String(s % 60).padStart(2, "0");
    }, 250);
  }

  function stopListening(reason) {
    const r = rec;
    if (!r) return;
    rec = null;
    clearTimeout(r.maxTimer);
    clearInterval(timerId);
    r.proc.onaudioprocess = null;
    try { r.source.disconnect(); r.proc.disconnect(); } catch (e) { /* already disconnected */ }
    r.stream.getTracks().forEach((t) => t.stop());
    const seconds = r.length / ctx.sampleRate;
    if (!r.heard || seconds < 0.5) {
      setPhase("idle");
      showHeard(args.heard);
      setStatus(TEXT.noSpeech, "warn");
      return;
    }
    const pcm = new Float32Array(r.length);
    let offset = 0;
    r.chunks.forEach((c) => { pcm.set(c, offset); offset += c.length; });
    const wav = encodeWav(downsample(pcm, ctx.sampleRate, TARGET_RATE), TARGET_RATE);
    const id = Date.now().toString(36) + "-" + Math.random().toString(36).slice(2, 8);
    pendingId = id;
    clearTimeout(pendingTimer);
    pendingTimer = setTimeout(() => {
      if (pendingId !== id) return;
      pendingId = "";
      setPhase("idle");
      showHeard(args.heard);
      showReplyText(args.reply);
      setStatus(TEXT.slow, "warn");
    }, REPLY_TIMEOUT_MS);
    setPhase("thinking");
    setStatus("");
    placeholder(el.heard, "Turning your words into text…");
    dots(el.reply);
    setValue({ id: id, wav: toBase64(wav), seconds: Math.round(seconds * 10) / 10 });
  }

  // ---------- captions ----------
  function showHeard(text) {
    if (text) { el.heard.textContent = text; el.hint.hidden = false; }
    else { placeholder(el.heard, "Your words will appear here."); el.hint.hidden = true; }
    syncHeight();
  }
  function showReplyText(text) {
    if (text) el.reply.textContent = text;
    else placeholder(el.reply, "Tap the mic and ask about activities, dates or prices.");
    syncHeight();
  }
  function prepareReveal(text) {
    el.reply.replaceChildren();
    words = [];
    shownWords = 0;
    String(text || "").split(/(\s+)/).forEach((part) => {
      if (!part) return;
      if (/^\s+$/.test(part)) { el.reply.appendChild(document.createTextNode(part)); return; }
      const span = document.createElement("span");
      span.className = "w later";
      span.textContent = part;
      el.reply.appendChild(span);
      words.push(span);
    });
    el.reply.scrollTop = 0;
    syncHeight();
  }
  function reveal(all) {
    let target = words.length;
    if (!all && playback) {
      const t = playback.time();
      let d = playback.duration();
      if (!isFinite(d) || d <= 0) d = Math.max(1, el.reply.textContent.length / 14);  // ~14 characters a second
      target = Math.min(words.length, Math.ceil(words.length * Math.min(1, (t / d) * 1.05)));
    }
    if (target <= shownWords) return;
    for (let i = shownWords; i < target; i++) words[i].classList.remove("later");
    shownWords = target;
    const last = words[target - 1];
    if (!all && last && last.offsetTop + last.offsetHeight > el.reply.scrollTop + el.reply.clientHeight)
      el.reply.scrollTop = last.offsetTop + last.offsetHeight + 8 - el.reply.clientHeight;  // keep the spoken word in view
  }

  // ---------- playing the reply ----------
  function fromBase64(b64) {
    const s = atob(b64);
    const out = new Uint8Array(s.length);
    for (let i = 0; i < s.length; i++) out[i] = s.charCodeAt(i);
    return out;
  }

  async function playElement(bytes) {
    if (!ctx) throw new Error("no audio context");   // nobody clicked the mic on this page yet
    if (ctx.state !== "running") await ctx.resume();
    if (ctx.state !== "running") throw new Error("audio context suspended");
    const url = URL.createObjectURL(new Blob([bytes], { type: "audio/mpeg" }));
    const audio = el.audio;
    const done = () => { if (playback && playback.audio === audio && playback.url === url) finishReply(); };
    audio.onended = done;
    audio.onerror = done;
    playback = { audio: audio, url: url, time: () => audio.currentTime, duration: () => audio.duration,
      stop: () => { audio.pause(); } };
    audio.src = url;
    try { await audio.play(); }
    catch (e) { playback = null; URL.revokeObjectURL(url); throw e; }
  }

  async function playBuffer(bytes) {          // fallback: decode and play through Web Audio directly
    if (!ctx || ctx.state !== "running") throw new Error("audio context not running");
    const buffer = await ctx.decodeAudioData(bytes.buffer.slice(0));
    const src = ctx.createBufferSource();
    src.buffer = buffer;
    src.connect(botAnalyser);
    const t0 = ctx.currentTime;
    playback = { src: src, time: () => ctx.currentTime - t0, duration: () => buffer.duration,
      stop: () => { try { src.stop(); } catch (e) { /* not started */ } } };
    src.onended = () => { if (playback && playback.src === src) finishReply(); };
    src.start();
  }

  function bringIntoView() {      // the page may have scrolled down to the new chat bubbles
    try {
      const frame = window.frameElement;
      const top = frame.getBoundingClientRect().top;
      if (top < -40 || top > window.parent.innerHeight * 0.4) frame.scrollIntoView({ block: "start", behavior: "smooth" });
    } catch (e) { /* not reachable: leave the page where it is */ }
  }

  async function startReply(text, audioB64, notice) {
    el.replay.hidden = true;
    lastReply = { text: text, audio: audioB64 };
    if (!audioB64) {
      showReplyText(text);
      setPhase("idle");
      if (notice) setStatus(notice, "warn");
      return;
    }
    prepareReveal(text);
    bringIntoView();
    setPhase("speaking");
    setStatus("");
    const bytes = fromBase64(audioB64);
    try { await playElement(bytes); }
    catch (e1) {
      try { await playBuffer(bytes); }
      catch (e2) {
        playback = null;
        reveal(true);
        setPhase("idle");
        el.replay.hidden = false;
        setStatus(TEXT.blocked, "warn");
        return;
      }
    }
    startLoop();
  }

  function finishReply() {
    const p = playback;
    playback = null;
    if (p && p.url) URL.revokeObjectURL(p.url);
    reveal(true);
    if (phase === "speaking") setPhase("idle");
  }

  function stopSpeaking() {
    const p = playback;
    if (!p) return;
    playback = null;
    p.stop();
    if (p.url) URL.revokeObjectURL(p.url);
    reveal(true);
  }

  // ---------- WAV encoding ----------
  function downsample(input, inRate, outRate) {
    if (outRate >= inRate) return input;
    const ratio = inRate / outRate;
    const out = new Float32Array(Math.floor(input.length / ratio));
    for (let i = 0; i < out.length; i++) {   // average each block: a simple low-pass before decimating
      const start = Math.floor(i * ratio), end = Math.min(input.length, Math.floor((i + 1) * ratio));
      let sum = 0;
      for (let j = start; j < end; j++) sum += input[j];
      out[i] = end > start ? sum / (end - start) : 0;
    }
    return out;
  }
  function encodeWav(samples, rate) {
    const view = new DataView(new ArrayBuffer(44 + samples.length * 2));
    const text = (offset, s) => { for (let i = 0; i < s.length; i++) view.setUint8(offset + i, s.charCodeAt(i)); };
    text(0, "RIFF"); view.setUint32(4, 36 + samples.length * 2, true); text(8, "WAVE");
    text(12, "fmt "); view.setUint32(16, 16, true); view.setUint16(20, 1, true); view.setUint16(22, 1, true);
    view.setUint32(24, rate, true); view.setUint32(28, rate * 2, true); view.setUint16(32, 2, true); view.setUint16(34, 16, true);
    text(36, "data"); view.setUint32(40, samples.length * 2, true);
    for (let i = 0, o = 44; i < samples.length; i++, o += 2) {
      const x = Math.max(-1, Math.min(1, samples[i]));
      view.setInt16(o, x < 0 ? x * 0x8000 : x * 0x7fff, true);
    }
    return new Uint8Array(view.buffer);
  }
  function toBase64(bytes) {
    let s = "";
    for (let i = 0; i < bytes.length; i += 0x8000) s += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
    return btoa(s);
  }

  // ---------- events ----------
  el.mic.addEventListener("click", () => {
    if (phase === "listening") { stopListening("tap"); return; }
    if (phase === "starting") { startAttempt++; setPhase("idle"); setStatus(""); return; }  // cancel the mic start
    if (phase === "thinking") return;
    if (phase === "speaking") { stopSpeaking(); setPhase("idle"); }   // tap to interrupt and talk
    startListening();
  });
  el.replay.addEventListener("click", () => {
    if (!lastReply || !lastReply.audio) return;
    try { ensureAudio(); } catch (e) { return; }
    startReply(lastReply.text, lastReply.audio, "");
  });

  function onRender(a) {
    args = a || {};
    el.consent.textContent = args.consent || "";
    el.youName.textContent = args.you || "You";
    el.youInitials.textContent = initials(args.you || "You");
    el.botName.textContent = args.bot || "Assistant";

    if (pendingId && args.ack === pendingId) {
      if (args.turn_for === pendingId) {                  // the reply to this recording is here: say it
        pendingId = "";
        clearTimeout(pendingTimer);
        showHeard(args.heard);
        startReply(args.reply, args.audio, args.notice_for === args.turn_for ? args.notice : "");
      } else if (args.notice_for === pendingId) {         // nothing usable was heard, or Gemini failed
        pendingId = "";
        clearTimeout(pendingTimer);
        showHeard("");
        showReplyText(args.reply);
        setPhase("idle");
        setStatus(args.notice, "warn");
      } else {                                            // transcript is back, reply still on its way
        showHeard(args.heard);
        setPhase("thinking");
      }
    } else if (!pendingId && phase === "idle") {          // first load, or a rerun from typed chat
      showHeard(args.heard);
      if (!playback) showReplyText(args.reply);
    }
    syncHeight();
  }

  window.addEventListener("message", (event) => {
    const data = event.data;
    if (data && data.type === "streamlit:render") onRender(data.args);
  });
  if (window.ResizeObserver) new ResizeObserver(syncHeight).observe(document.body);

  setPhase("idle");
  showHeard("");
  showReplyText("");
  if (!supported) setStatus(TEXT.unsupported, "warn");
  // Say up front what will happen (or that the mic is already blocked), before the first tap.
  else if (navigator.permissions && navigator.permissions.query) {
    navigator.permissions.query({ name: "microphone" }).then((p) => {
      const show = () => {
        if (phase !== "idle") return;
        if (p.state === "denied") { el.call.dataset.mic = "blocked"; setPhase("idle"); setStatus(TEXT.blocked_mic, "warn"); }
        else if (p.state === "prompt") { delete el.call.dataset.mic; setPhase("idle"); setStatus(TEXT.permission); }
        else { delete el.call.dataset.mic; setPhase("idle"); setStatus(""); }
      };
      show();
      p.onchange = show;
    }, () => {});
  }
  post("streamlit:componentReady", { apiVersion: 1 });
  syncHeight();
})();
