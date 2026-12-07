"""Injecting the stylesheet and the small browser script (chat auto-scroll, frame titles)."""
from __future__ import annotations

import streamlit as st

from ui.styles import CSS


def inject_css() -> None:
    """Style-only st.html goes to the event container, so it takes no space on the page."""
    st.html(f"<style>{CSS}</style>")



# Chat page: smooth auto-scroll to the newest message. Installed once per page load (guarded), it watches the page
# for new chat bubbles, the typing indicator and reply text, and scrolls when the customer presses Enter.
AUTO_SCROLL_JS = """
<script>
(() => {
  if (window.__pawnaAutoScroll) return;
  window.__pawnaAutoScroll = true;
  const CHAT = '[data-testid="stChatMessage"], [data-testid="stSpinner"], .pv-typing';
  const toBottom = () => {
    const main = document.querySelector('[data-testid="stMain"]') || document.querySelector('.stMain')
      || document.querySelector('section.main');
    if (main && main.scrollHeight > main.clientHeight + 1) {
      main.scrollTo({ top: main.scrollHeight, behavior: 'smooth' });
    }
    window.scrollTo({ top: document.documentElement.scrollHeight, behavior: 'smooth' });
  };
  let pending = false;
  const schedule = () => {
    if (pending) return;
    pending = true;
    requestAnimationFrame(() => { pending = false; setTimeout(toBottom, 60); });
  };
  const isChat = (n) => n.nodeType === 1 && (n.matches(CHAT) || n.querySelector(CHAT) || n.closest('[data-testid="stChatMessage"]'));
  // Screen readers: give the voice panel's frame a readable name (Streamlit titles it after the component id).
  const nameFrames = () => {
    document.querySelectorAll('iframe[title="voice.voice_call"]').forEach((f) => f.setAttribute('title', 'Voice call panel'));
    document.querySelectorAll('[class*="st-key-squad-story"] iframe').forEach((f) => f.setAttribute('title', 'Squad Story'));
  };
  nameFrames();
  new MutationObserver((mutations) => {
    nameFrames();
    if (!document.querySelector('[data-testid="stChatInput"]')) return;  // only on the chat page
    for (const m of mutations) {
      for (const n of m.addedNodes) {
        if (isChat(n)) { schedule(); return; }
      }
    }
  }).observe(document.body, { childList: true, subtree: true });
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey && e.target.closest && e.target.closest('[data-testid="stChatInput"]')) {
      setTimeout(toBottom, 80);
    }
  }, true);
})();
</script>
"""



def enable_chat_autoscroll() -> None:
        """Add the browser script that keeps the newest chat message in view."""
        try:
          st.html(AUTO_SCROLL_JS, unsafe_allow_javascript=True)
        except TypeError:
          pass
