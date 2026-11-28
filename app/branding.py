"""BRANDING: logo helpers, the animated splash screen, the login-screen look, and the embedded logo."""
import base64
import io
import time

import streamlit as st

# ================================================================== BRANDING
# ======================= BRANDING & SPLASH =======================
# The logo image itself lives in LOGO_B64 / ICON_B64 (see BRAND ASSETS at the bottom of this file).
# The helpers below turn it into small HTML snippets used on every screen.
# Seconds the splash is visible. It fades out during its last half second.
SPLASH_SECONDS = 2.8


# The logo as a "data URI": an <img src="..."> that needs no separate image file.
def logo_uri() -> str:
    return "data:image/jpeg;base64," + LOGO_B64


# The small square emblem used as the browser-tab icon (falls back to an emoji if Pillow is missing).
def page_icon():
    try:
        from PIL import Image  # Pillow is installed together with Streamlit
        return Image.open(io.BytesIO(base64.b64decode(ICON_B64)))
    except Exception:
        return "🔎"


# Compact logo at the top of the sidebar, above the user / role line.
def sidebar_logo_html() -> str:
    return ('<div style="text-align:center;margin:-.3rem 0 .9rem">'
            f'<img src="{logo_uri()}" alt="QueryEasy" '
            'style="width:100%;max-width:230px;border-radius:14px;'
            'box-shadow:0 0 18px rgba(124,58,237,.45),0 0 2px rgba(34,211,238,.8)"></div>')


# Top header of the main workspace: logo next to the "QueryEasy" title.
def header_html() -> str:
    return ('<div style="display:flex;align-items:center;gap:.9rem;margin:.1rem 0 .4rem">'
            f'<img src="{logo_uri()}" alt="QueryEasy logo" '
            'style="height:64px;width:auto;border-radius:12px;'
            'box-shadow:0 0 16px rgba(34,211,238,.45),0 0 2px rgba(167,139,250,.9)">'
            '<div style="font-size:2.3rem;font-weight:800;line-height:1.1;'
            'background:linear-gradient(90deg,#22d3ee,#a78bfa,#f472b6);'
            '-webkit-background-clip:text;background-clip:text;color:transparent">QueryEasy</div></div>')


# Full-screen splash. Effects: grid background, floating particles, a spinning neon ring,
# the logo zooming in out of a blur then glowing, a light scan line, a loading bar,
# and a fade-out. NOTE: no blank lines or indentation inside the HTML on purpose -
# Streamlit's markdown would treat them as the end of the HTML block / a code block.
SPLASH_HTML = """<style>
.qe-splash { position: fixed; inset: 0; z-index: 999999; overflow: hidden; display: flex; flex-direction: column;
  align-items: center; justify-content: center; gap: 1.8rem;
  background: radial-gradient(ellipse at center, #10204a 0%, #070b1a 58%, #02040b 100%);
  animation: qe-sp-out .5s ease-in 2.3s forwards; }
.qe-splash::before { content: ""; position: absolute; inset: -60px; opacity: .55;
  background-image: linear-gradient(rgba(34,211,238,.13) 1px, transparent 1px), linear-gradient(90deg, rgba(34,211,238,.13) 1px, transparent 1px);
  background-size: 46px 46px; -webkit-mask-image: radial-gradient(ellipse at center, #000 20%, transparent 72%);
  mask-image: radial-gradient(ellipse at center, #000 20%, transparent 72%); animation: qe-sp-grid 3s linear infinite; }
.qe-sp-stage { position: relative; display: flex; align-items: center; justify-content: center; width: min(86vw, 600px); }
.qe-sp-ring { position: absolute; width: min(70vw, 460px); aspect-ratio: 1; border-radius: 50%;
  background: conic-gradient(from 0deg, transparent 0%, #22d3ee 25%, #a78bfa 50%, #f472b6 72%, transparent 78%);
  -webkit-mask: radial-gradient(circle, transparent 66%, #000 67%, #000 69%, transparent 70%);
  mask: radial-gradient(circle, transparent 66%, #000 67%, #000 69%, transparent 70%);
  filter: blur(.4px) drop-shadow(0 0 10px #22d3ee); opacity: 0; animation: qe-sp-ring-in .8s ease .2s forwards, qe-sp-spin 2.6s linear infinite; }
.qe-sp-logo { position: relative; width: 100%; height: auto;
  -webkit-mask-image: radial-gradient(ellipse at center, #000 56%, transparent 100%);
  mask-image: radial-gradient(ellipse at center, #000 56%, transparent 100%);
  animation: qe-sp-in 1.1s cubic-bezier(.2,.85,.25,1) both, qe-sp-glow 1.6s ease-in-out 1.1s infinite; }
.qe-sp-scan { position: absolute; left: 0; right: 0; top: 0; height: 3px; opacity: 0;
  background: linear-gradient(90deg, transparent, #22d3ee, #f472b6, transparent);
  box-shadow: 0 0 22px 6px rgba(34,211,238,.55); animation: qe-sp-scan 1.5s ease-in-out .5s both; }
.qe-sp-bar { width: min(62vw, 380px); height: 4px; border-radius: 4px; background: rgba(255,255,255,.12); overflow: hidden; }
.qe-sp-bar i { display: block; height: 100%; width: 0; border-radius: 4px; background: linear-gradient(90deg, #22d3ee, #a78bfa, #f472b6);
  box-shadow: 0 0 12px #a78bfa; animation: qe-sp-load 2.2s cubic-bezier(.4,.1,.3,1) .2s forwards; }
.qe-sp-text { margin-top: -1rem; color: #7dd3fc; font: 600 .78rem/1 monospace; letter-spacing: .32em; text-transform: uppercase;
  animation: qe-sp-blink 1s ease-in-out infinite; }
.qe-sp-dots span { position: absolute; width: 4px; height: 4px; border-radius: 50%; background: #22d3ee; box-shadow: 0 0 10px #22d3ee;
  opacity: 0; animation: qe-sp-dot 2.6s ease-in-out infinite; }
.qe-sp-dots span:nth-child(1) { left: 12%; top: 70%; animation-delay: .1s; }
.qe-sp-dots span:nth-child(2) { left: 24%; top: 22%; animation-delay: .6s; background: #a78bfa; box-shadow: 0 0 10px #a78bfa; }
.qe-sp-dots span:nth-child(3) { left: 38%; top: 82%; animation-delay: 1.1s; }
.qe-sp-dots span:nth-child(4) { left: 61%; top: 16%; animation-delay: .3s; background: #f472b6; box-shadow: 0 0 10px #f472b6; }
.qe-sp-dots span:nth-child(5) { left: 76%; top: 76%; animation-delay: .9s; }
.qe-sp-dots span:nth-child(6) { left: 88%; top: 30%; animation-delay: 1.4s; background: #a78bfa; box-shadow: 0 0 10px #a78bfa; }
@keyframes qe-sp-in { 0% { opacity: 0; transform: scale(.55); filter: blur(16px) brightness(2.2); } 60% { opacity: 1; filter: blur(0) brightness(1.4); } 100% { opacity: 1; transform: scale(1); filter: none; } }
@keyframes qe-sp-glow { 0%, 100% { filter: brightness(1); } 50% { filter: brightness(1.28) saturate(1.2); } }
@keyframes qe-sp-ring-in { to { opacity: .9; } }
@keyframes qe-sp-spin { to { transform: rotate(360deg); } }
@keyframes qe-sp-scan { 0% { top: 0; opacity: 0; } 12% { opacity: 1; } 88% { opacity: 1; } 100% { top: 100%; opacity: 0; } }
@keyframes qe-sp-load { to { width: 100%; } }
@keyframes qe-sp-blink { 50% { opacity: .45; } }
@keyframes qe-sp-grid { to { background-position: 46px 46px; } }
@keyframes qe-sp-dot { 0%, 100% { opacity: 0; transform: translateY(14px); } 50% { opacity: .9; transform: translateY(-22px); } }
@keyframes qe-sp-out { to { opacity: 0; visibility: hidden; } }
@media (prefers-reduced-motion: reduce) { .qe-splash *, .qe-splash::before { animation-duration: .01ms !important; animation-iteration-count: 1 !important; } }
</style>
<div class="qe-splash">
<div class="qe-sp-dots"><span></span><span></span><span></span><span></span><span></span><span></span></div>
<div class="qe-sp-scan"></div>
<div class="qe-sp-stage"><div class="qe-sp-ring"></div><img class="qe-sp-logo" alt="QueryEasy" src="__LOGO__"></div>
<div class="qe-sp-bar"><i></i></div>
<div class="qe-sp-text">Initializing secure engine</div>
</div>"""


# Show the splash once per browser session (a page reload starts a new session, so it plays again).
# st.empty() is a placeholder: we fill it, wait, then clear it so the login screen appears.
def show_splash():
    ss = st.session_state
    if ss.get("splash_done"):
        return
    holder = st.empty()
    holder.markdown(SPLASH_HTML.replace("__LOGO__", logo_uri()), unsafe_allow_html=True)
    time.sleep(SPLASH_SECONDS)
    holder.empty()
    ss["splash_done"] = True


# CSS = the look and animations of the login window (Streamlit lets us inject it as HTML).
# Main effects: moving gradient background, floating glowing circles, glass card that
# slides up, shining title, shimmering buttons, shaking error box, check-mark animation.
CSS = """
<style>
/* ---------- animated background ---------- */
.stApp {
  background: linear-gradient(120deg, #0b1020, #1a1146, #0a2a43, #0b1020);
  background-size: 300% 300%;
  animation: qe-bg 14s ease infinite;
}
@keyframes qe-bg { 0%{background-position:0% 50%} 50%{background-position:100% 50%} 100%{background-position:0% 50%} }

/* glowing colour orbs. They are drawn by a pseudo-element on .stApp (not by a <div> inside the page)
   because the glass card below uses backdrop-filter, which would trap any fixed element inside it. */
.stApp::before { content: ""; position: fixed; inset: -10%; z-index: 0; pointer-events: none;
  background: radial-gradient(circle at 8% 22%, rgba(124,58,237,.50), transparent 28%),
              radial-gradient(circle at 94% 48%, rgba(6,182,212,.45), transparent 32%),
              radial-gradient(circle at 36% 100%, rgba(236,72,153,.42), transparent 28%);
  animation: qe-float 12s ease-in-out infinite; }
@keyframes qe-float { 0%,100%{transform:translate(0,0) scale(1)} 33%{transform:translate(40px,-50px) scale(1.15)} 66%{transform:translate(-30px,30px) scale(.9)} }

/* ---------- the glass card: the whole login page content sits inside it ---------- */
.block-container { position: relative; z-index: 1; max-width: 520px; margin: 4.5rem auto 0 auto;
  padding: 1.5rem 1.6rem 1.4rem !important;
  background: rgba(255,255,255,.07); -webkit-backdrop-filter: blur(18px); backdrop-filter: blur(18px);
  border: 1px solid rgba(255,255,255,.18); border-radius: 24px; box-shadow: 0 14px 50px rgba(0,0,0,.5);
  animation: qe-rise .8s cubic-bezier(.2,.9,.3,1.1) both; }
header[data-testid="stHeader"] { background: transparent; }

/* ---------- logo (top of the card) + typewriter tagline ---------- */
.qe-logo-wrap { text-align: center; margin: -.2rem 0 0; }
.qe-logo { width: 100%; max-width: 400px; height: auto;
  -webkit-mask-image: radial-gradient(ellipse at center, #000 58%, transparent 100%);
  mask-image: radial-gradient(ellipse at center, #000 58%, transparent 100%);
  animation: qe-drop .9s cubic-bezier(.2,.9,.3,1.3) both, qe-logo-glow 3.6s ease-in-out 1s infinite; }
@keyframes qe-logo-glow { 0%,100%{ filter: brightness(1) } 50%{ filter: brightness(1.2) saturate(1.15) } }
@keyframes qe-shine { to { background-position: 300% 0; } }
@keyframes qe-drop { from{opacity:0; transform:translateY(-40px) scale(.8)} to{opacity:1; transform:none} }
.qe-tag { display:block; width: 26ch; max-width:100%; margin: .2rem auto 1.1rem; overflow:hidden; white-space:nowrap;
  border-right: 2px solid #22d3ee; color:#cbd5e1; font-family: monospace; text-align:left;
  animation: qe-type 2.6s steps(26) .5s both, qe-caret .8s step-end infinite; }
@keyframes qe-type { from{width:0} to{width:26ch} }
@keyframes qe-caret { 50%{border-color:transparent} }

/* ---------- the form panel inside the card ---------- */
[data-testid="stForm"] { background: rgba(0,0,0,.22); border: 1px solid rgba(255,255,255,.12);
  border-radius: 16px; padding: 1.1rem; }
@keyframes qe-rise { from{opacity:0; transform:translateY(50px) scale(.96)} to{opacity:1; transform:none} }

.stTextInput input { background: rgba(255,255,255,.08) !important; color:#fff !important;
  border: 1px solid rgba(255,255,255,.2) !important; border-radius: 12px !important;
  transition: box-shadow .3s, border-color .3s, transform .3s; }
.stTextInput input:focus { border-color:#22d3ee !important; box-shadow: 0 0 0 3px rgba(34,211,238,.35), 0 0 22px rgba(34,211,238,.4) !important; transform: translateY(-2px); }
.stTextInput label p { color:#e2e8f0 !important; }

/* ---------- shimmering button ---------- */
[data-testid="stFormSubmitButton"] button { width:100%; border:none; border-radius:12px; color:#fff; font-weight:700;
  background: linear-gradient(90deg,#06b6d4,#7c3aed,#ec4899,#06b6d4); background-size: 300% 100%;
  animation: qe-shine 4s linear infinite; transition: transform .2s, box-shadow .2s; }
[data-testid="stFormSubmitButton"] button:hover { transform: translateY(-3px) scale(1.02); box-shadow: 0 8px 28px rgba(124,58,237,.7); }
[data-testid="stFormSubmitButton"] button:active { transform: scale(.97); }

/* ---------- tabs ---------- */
.stTabs [data-baseweb="tab"] p { color:#e2e8f0; font-weight:600; }
.stTabs [data-baseweb="tab-highlight"] { background: linear-gradient(90deg,#22d3ee,#a78bfa); height:3px; }

/* ---------- alerts + success check ---------- */
.qe-alert { padding:.7rem 1rem; border-radius:12px; margin-top:.8rem; color:#fff; font-weight:500; }
.qe-bad { background: rgba(239,68,68,.25); border:1px solid #ef4444; animation: qe-shake .5s; }
.qe-good { background: rgba(16,185,129,.25); border:1px solid #10b981; animation: qe-rise .5s both; }
@keyframes qe-shake { 10%,90%{transform:translateX(-2px)} 20%,80%{transform:translateX(5px)} 30%,50%,70%{transform:translateX(-9px)} 40%,60%{transform:translateX(9px)} }

.qe-check { display:flex; flex-direction:column; align-items:center; gap:.6rem; padding:2rem 0; color:#fff; font-weight:700; font-size:1.2rem; }
.qe-check svg { width:96px; height:96px; filter: drop-shadow(0 0 14px #10b981); animation: qe-pop .6s ease both; }
.qe-check circle { stroke:#10b981; stroke-width:3; fill:none; stroke-dasharray:151; stroke-dashoffset:151; animation: qe-draw .7s ease forwards; }
.qe-check path { stroke:#10b981; stroke-width:4; fill:none; stroke-linecap:round; stroke-linejoin:round; stroke-dasharray:40; stroke-dashoffset:40; animation: qe-draw .5s .6s ease forwards; }
@keyframes qe-draw { to { stroke-dashoffset: 0; } }
@keyframes qe-pop { 0%{transform:scale(.3);opacity:0} 70%{transform:scale(1.15)} 100%{transform:scale(1);opacity:1} }

@media (prefers-reduced-motion: reduce) { * { animation-duration: .01ms !important; animation-iteration-count: 1 !important; } }
</style>
"""

# The official logo (centered at the top of the glass card) and the typewriter tagline.
# "__LOGO__" is replaced with the embedded image when the page is drawn.
HERO = ('<div class="qe-logo-wrap"><img class="qe-logo" alt="QueryEasy" src="__LOGO__"></div>'
        '<span class="qe-tag">Ask your data. Stay private.</span>')

# The animated green check mark shown after a successful login.
CHECK = """
<div class="qe-check">
  <svg viewBox="0 0 52 52"><circle cx="26" cy="26" r="24"/><path d="M14 27l8 8 16-16"/></svg>
  <div>Welcome, {name}!</div>
</div>
"""


# ================================================================== BRAND ASSETS
# The official QueryEasy logo, embedded as Base64 so no separate image file
# has to ship alongside it. LOGO_B64 = 520px-wide JPEG. ICON_B64 = 96px square JPEG (browser-tab icon).
# To change the logo, re-encode the new image and paste it here.
LOGO_B64 = "".join("""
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
""".split())
ICON_B64 = "".join("""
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
""".split())