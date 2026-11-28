"""THEME: colour themes and the CSS that gives the app its dashboard look."""
import streamlit as st

THEMES = {
    "Ocean Blue": dict(bg="#050b1e", p1="#0a1535", p2="#0d1b45", line="#1b3a8a", acc="#22d3ee", acc2="#2563eb", text="#e6edff", mute="#8fa3d1"),
    "Midnight Purple": dict(bg="#0a0714", p1="#140c2b", p2="#1b1040", line="#4c2f9e", acc="#c084fc", acc2="#7c3aed", text="#f1e9ff", mute="#a99bd1"),
    "Emerald Night": dict(bg="#04120f", p1="#082019", p2="#0b2d23", line="#126b52", acc="#34d399", acc2="#059669", text="#e4fff5", mute="#8fc9b3"),
}
DEFAULT_THEME = "Ocean Blue"

CSS = """<style>
.stApp{background:radial-gradient(ellipse at top left,var(--p2),var(--bg) 60%);color:var(--text)}
header[data-testid="stHeader"]{background:transparent}
.block-container{padding:1rem 1.6rem 4.5rem;max-width:100%}
h1,h2,h3,h4,p,label,span,div{color:inherit}
[data-testid="stSidebar"]{background:linear-gradient(180deg,var(--p1),var(--bg));border-right:1px solid var(--line)}
[data-testid="stSidebar"] .stButton>button{justify-content:flex-start;background:transparent;border:1px solid transparent;color:var(--mute);border-radius:10px;padding:.5rem .9rem;font-weight:600}
[data-testid="stSidebar"] .stButton>button:hover{border-color:var(--line);color:var(--text)}
.stButton>button[kind="primary"],.stFormSubmitButton>button[kind="primary"]{background:linear-gradient(90deg,var(--acc2),var(--acc));color:#fff;border:0;font-weight:700;box-shadow:0 0 14px color-mix(in srgb,var(--acc) 40%,transparent)}
.stButton>button[kind="secondary"],.stFormSubmitButton>button{background:var(--p2);color:var(--text);border:1px solid var(--line);border-radius:10px}
.stButton>button:hover{border-color:var(--acc)}
[data-testid="stVerticalBlockBorderWrapper"]{background:linear-gradient(160deg,var(--p2),var(--p1));border:1px solid var(--line)!important;border-radius:14px;box-shadow:0 0 18px color-mix(in srgb,var(--acc2) 18%,transparent)}
.stTextArea textarea,.stTextInput input,[data-baseweb="select"]>div{background:var(--p1)!important;color:var(--text)!important;border:1px solid var(--line)!important;border-radius:10px}
[data-testid="stExpander"]{border:1px solid var(--line);border-radius:12px;background:var(--p1)}
.stTabs [data-baseweb="tab"]{color:var(--mute)}.stTabs [aria-selected="true"]{color:var(--acc)}
.qe-top{display:flex;align-items:center;gap:.6rem;justify-content:flex-end;height:100%;padding-top:1.6rem}
.qe-pill{display:inline-flex;align-items:center;gap:.45rem;padding:.35rem .8rem;border-radius:20px;border:1px solid var(--line);background:var(--p1);font-size:.85rem}
.qe-dot{width:9px;height:9px;border-radius:50%;background:#22c55e;box-shadow:0 0 8px #22c55e}.qe-dot.off{background:#ef4444;box-shadow:0 0 8px #ef4444}
.qe-av{width:34px;height:34px;border-radius:50%;background:linear-gradient(135deg,var(--acc2),var(--acc));display:flex;align-items:center;justify-content:center;font-weight:800;color:#fff}
.qe-hero{display:flex;justify-content:space-between;align-items:center;padding:1.1rem 1.4rem;border:1px solid var(--line);border-radius:14px;margin:.4rem 0 1rem;background:linear-gradient(100deg,var(--p2),var(--p1) 60%,color-mix(in srgb,var(--acc2) 25%,var(--p1)))}
.qe-hero h2{margin:0;font-size:1.5rem}.qe-hero p{margin:.2rem 0 0;color:var(--mute)}.acc{color:var(--acc)}
.qe-brand{text-align:right;font-size:1.6rem;font-weight:800}.qe-brand small{display:block;font-size:.72rem;font-weight:500;color:var(--mute)}
.qe-stats{display:grid;grid-template-columns:repeat(4,1fr);gap:.8rem;margin-bottom:1rem}
.qe-stat{display:flex;align-items:center;gap:.8rem;padding:.9rem 1rem;border:1px solid var(--line);border-radius:14px;background:linear-gradient(160deg,var(--p2),var(--p1))}
.qe-stat .ic{font-size:1.6rem}.qe-stat b{font-size:1.5rem;display:block;line-height:1.1}.qe-stat span{color:var(--mute);font-size:.8rem}
.qe-h{font-weight:700;margin:0 0 .6rem;font-size:1rem}.qe-h span{color:var(--acc)}
.qe-kv{display:flex;justify-content:space-between;padding:.35rem 0;border-bottom:1px solid color-mix(in srgb,var(--line) 50%,transparent);font-size:.88rem}.qe-kv span{color:var(--mute)}
.qe-tbl{width:100%;border-collapse:collapse;font-size:.85rem}.qe-tbl th{color:var(--mute);text-align:left;font-weight:600;padding:.3rem .4rem}.qe-tbl td{padding:.45rem .4rem;border-top:1px solid color-mix(in srgb,var(--line) 50%,transparent)}
.qe-chip{padding:.1rem .55rem;border-radius:12px;font-size:.75rem;font-weight:700}.qe-chip.good{background:rgba(34,197,94,.15);color:#4ade80}.qe-chip.bad{background:rgba(239,68,68,.15);color:#f87171}
.qe-role{display:inline-block;padding:.05rem .5rem;border-radius:8px;background:var(--acc2);color:#fff;font-size:.7rem;font-weight:700}
.qe-foot{position:fixed;left:0;right:0;bottom:0;z-index:99;display:flex;justify-content:space-between;padding:.35rem 1.2rem;background:var(--bg);border-top:1px solid var(--line);color:var(--mute);font-size:.75rem}
</style>"""


def inject_theme(name: str):
    t = THEMES.get(name) or THEMES[DEFAULT_THEME]
    root = ":root{" + "".join(f"--{k}:{v};" for k, v in t.items()) + "}"
    st.markdown(f"<style>{root}</style>" + CSS, unsafe_allow_html=True)
