"""
AKASHA — Animated UI
Uses st.components.v1.html for the splash so CSS animations work properly.
Run: python -m streamlit run ui/app.py
"""

import sys, os, tempfile, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import streamlit as st
import streamlit.components.v1 as components
from akasha_core.main import AKASHAPipeline, GREETING, AKASHA_NAME, TEAM_NAMES, VERSION
from akasha_core.personality.honesty_layer import USER_PROFILES

st.set_page_config(
    page_title            = "AKASHA — आकाश",
    page_icon             = "✦",
    layout                = "wide",
    initial_sidebar_state = "expanded",
)

# ════════════════════════════════════════════════════════════════════════════
# SPLASH — rendered in iframe so CSS animations work
# ════════════════════════════════════════════════════════════════════════════
if "animation_done" not in st.session_state:
    st.session_state.animation_done = False

if not st.session_state.animation_done:

    st.markdown("""
    <style>
      header[data-testid="stHeader"]   { display:none !important; }
      footer                           { display:none !important; }
      section[data-testid="stSidebar"] { display:none !important; }
      .block-container { padding:0 !important; }
      body, .stApp { background:#080810 !important; }
    </style>
    """, unsafe_allow_html=True)

    components.html("""
<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<style>
  @import url('https://fonts.googleapis.com/css2?family=Cormorant+Garamond:ital,wght@0,300;1,300&display=swap');

  * { margin:0; padding:0; box-sizing:border-box; }

  body {
    background: #080810;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    min-height: 100vh;
    text-align: center;
    font-family: 'Cormorant Garamond', serif;
    overflow: hidden;
  }

  svg {
    width: 280px;
    height: 280px;
    margin-bottom: 2rem;
    animation: fadeInScale 1s ease forwards;
  }

  .m-line {
    stroke-dasharray: 800;
    stroke-dashoffset: 800;
    animation: draw 2s ease forwards;
  }
  .d1 { animation-delay: 0.1s; }
  .d2 { animation-delay: 0.4s; }
  .d3 { animation-delay: 0.7s; }
  .d4 { animation-delay: 1.0s; }
  .d5 { animation-delay: 1.2s; }

  .dot {
    opacity: 0;
    animation: popIn 0.3s ease forwards;
  }
  .dt1  { animation-delay: 1.4s; }
  .dt2  { animation-delay: 1.5s; }
  .dt3  { animation-delay: 1.6s; }
  .dt4  { animation-delay: 1.7s; }
  .dt5  { animation-delay: 1.8s; }
  .dt6  { animation-delay: 1.9s; }
  .dt7  { animation-delay: 2.0s; }
  .dt8  { animation-delay: 2.1s; }
  .dt9  { animation-delay: 2.2s; }
  .dt10 { animation-delay: 2.3s; }
  .dt11 { animation-delay: 2.4s; }
  .dt12 { animation-delay: 2.5s; }
  .dt13 { animation-delay: 2.6s; }

  .glow-center {
    animation: glow 2s ease-in-out infinite;
  }

  h1 {
    font-size: 3.5rem;
    font-weight: 300;
    color: #E05A00;
    letter-spacing: 0.2em;
    opacity: 0;
    animation: fadeUp 1s ease 1.6s forwards;
    text-shadow: 0 0 40px rgba(224,90,0,0.5);
  }

  .script {
    font-size: 1.2rem;
    color: #9A7050;
    letter-spacing: 0.06em;
    opacity: 0;
    animation: fadeUp 1s ease 1.9s forwards;
    margin-top: 0.2rem;
  }

  .tagline {
    font-size: 0.95rem;
    color: #5A4030;
    font-style: italic;
    opacity: 0;
    animation: fadeUp 1s ease 2.1s forwards;
    margin-top: 0.6rem;
  }

  .builder {
    font-size: 0.62rem;
    color: #3A2818;
    letter-spacing: 0.18em;
    text-transform: uppercase;
    opacity: 0;
    animation: fadeUp 1s ease 2.3s forwards;
    margin-top: 1.6rem;
    font-family: sans-serif;
  }

  .bar-wrap {
    width: 160px;
    height: 1px;
    background: rgba(255,255,255,0.06);
    margin: 1.6rem auto 0;
    overflow: hidden;
    opacity: 0;
    animation: fadeIn 0.5s ease 2.2s forwards;
  }

  .bar-fill {
    height: 100%;
    background: linear-gradient(90deg, #7F50DD, #E05A00, #FFD060);
    width: 0;
    animation: loadBar 2.2s ease 2.2s forwards;
  }

  .init-text {
    font-size: 0.6rem;
    color: #3A2818;
    letter-spacing: 0.22em;
    text-transform: uppercase;
    font-family: sans-serif;
    opacity: 0;
    margin-top: 0.5rem;
    animation: fadeIn 0.5s 2.3s forwards, blink 1.2s 2.3s infinite;
  }

  @keyframes draw        { to { stroke-dashoffset: 0; } }
  @keyframes popIn       { from { opacity:0; transform:scale(0); } to { opacity:1; transform:scale(1); } }
  @keyframes glow        { 0%,100%{ opacity:0.7; } 50%{ opacity:1; } }
  @keyframes fadeUp      { from { opacity:0; transform:translateY(10px); } to { opacity:1; transform:translateY(0); } }
  @keyframes fadeIn      { to { opacity:1; } }
  @keyframes fadeInScale { from { opacity:0; transform:scale(0.85); } to { opacity:1; transform:scale(1); } }
  @keyframes loadBar     { to { width:100%; } }
  @keyframes blink       { 0%,100%{ opacity:0.3; } 50%{ opacity:1; } }
</style>
</head>
<body>

<svg viewBox="0 0 280 280" xmlns="http://www.w3.org/2000/svg">
  <defs>
    <radialGradient id="cg" cx="50%" cy="50%" r="50%">
      <stop offset="0%"   stop-color="#FFFFFF"/>
      <stop offset="40%"  stop-color="#FFE578"/>
      <stop offset="100%" stop-color="#E05A00" stop-opacity="0"/>
    </radialGradient>
    <filter id="gf">
      <feGaussianBlur stdDeviation="3" result="b"/>
      <feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>
    </filter>
  </defs>

  <g stroke="#C04000" stroke-width="0.4" opacity="0.2" fill="none">
    <line class="m-line d1" x1="140" y1="6"   x2="252" y2="78"/>
    <line class="m-line d1" x1="252" y1="78"  x2="252" y2="202"/>
    <line class="m-line d1" x1="252" y1="202" x2="140" y2="274"/>
    <line class="m-line d1" x1="140" y1="274" x2="28"  y2="202"/>
    <line class="m-line d1" x1="28"  y1="202" x2="28"  y2="78"/>
    <line class="m-line d1" x1="28"  y1="78"  x2="140" y2="6"/>
    <line class="m-line d1" x1="140" y1="6"   x2="252" y2="202"/>
    <line class="m-line d1" x1="140" y1="6"   x2="28"  y2="202"/>
    <line class="m-line d1" x1="252" y1="78"  x2="28"  y2="202"/>
    <line class="m-line d1" x1="252" y1="78"  x2="28"  y2="78"/>
    <line class="m-line d1" x1="252" y1="202" x2="28"  y2="78"/>
    <line class="m-line d1" x1="140" y1="274" x2="252" y2="78"/>
    <line class="m-line d1" x1="140" y1="274" x2="28"  y2="78"/>
  </g>

  <g stroke="#D05000" stroke-width="0.7" opacity="0.45" fill="none">
    <line class="m-line d2" x1="140" y1="70"  x2="252" y2="78"/>
    <line class="m-line d2" x1="140" y1="70"  x2="28"  y2="78"/>
    <line class="m-line d2" x1="201" y1="105" x2="252" y2="78"/>
    <line class="m-line d2" x1="201" y1="105" x2="252" y2="202"/>
    <line class="m-line d2" x1="201" y1="175" x2="252" y2="202"/>
    <line class="m-line d2" x1="201" y1="175" x2="140" y2="274"/>
    <line class="m-line d2" x1="140" y1="210" x2="140" y2="274"/>
    <line class="m-line d2" x1="79"  y1="175" x2="140" y2="274"/>
    <line class="m-line d2" x1="79"  y1="175" x2="28"  y2="202"/>
    <line class="m-line d2" x1="79"  y1="105" x2="28"  y2="202"/>
    <line class="m-line d2" x1="79"  y1="105" x2="28"  y2="78"/>
    <line class="m-line d2" x1="140" y1="70"  x2="140" y2="6"/>
  </g>

  <g stroke="#E87020" stroke-width="1" opacity="0.7" fill="none">
    <line class="m-line d3" x1="140" y1="70"  x2="201" y2="105"/>
    <line class="m-line d3" x1="201" y1="105" x2="201" y2="175"/>
    <line class="m-line d3" x1="201" y1="175" x2="140" y2="210"/>
    <line class="m-line d3" x1="140" y1="210" x2="79"  y2="175"/>
    <line class="m-line d3" x1="79"  y1="175" x2="79"  y2="105"/>
    <line class="m-line d3" x1="79"  y1="105" x2="140" y2="70"/>
  </g>

  <g stroke="#FF8C30" stroke-width="2" opacity="0.9" fill="none" filter="url(#gf)">
    <line class="m-line d4" x1="140" y1="70"  x2="201" y2="175"/>
    <line class="m-line d4" x1="201" y1="175" x2="79"  y2="175"/>
    <line class="m-line d4" x1="79"  y1="175" x2="140" y2="70"/>
  </g>
  <g stroke="#C05010" stroke-width="1.6" opacity="0.85" fill="none">
    <line class="m-line d4" x1="140" y1="210" x2="201" y2="105"/>
    <line class="m-line d4" x1="201" y1="105" x2="79"  y2="105"/>
    <line class="m-line d4" x1="79"  y1="105" x2="140" y2="210"/>
  </g>

  <g stroke="#FF9040" stroke-width="1.2" opacity="0.65" fill="none">
    <line class="m-line d5" x1="140" y1="70"  x2="140" y2="210"/>
    <line class="m-line d5" x1="79"  y1="105" x2="201" y2="175"/>
    <line class="m-line d5" x1="201" y1="105" x2="79"  y2="175"/>
  </g>

  <g fill="#D05000" filter="url(#gf)">
    <circle class="dot dt1"  cx="140" cy="6"   r="4"/>
    <circle class="dot dt2"  cx="252" cy="78"  r="4"/>
    <circle class="dot dt3"  cx="252" cy="202" r="4"/>
    <circle class="dot dt4"  cx="140" cy="274" r="4"/>
    <circle class="dot dt5"  cx="28"  cy="202" r="4"/>
    <circle class="dot dt6"  cx="28"  cy="78"  r="4"/>
  </g>
  <g fill="#FF8030" filter="url(#gf)">
    <circle class="dot dt7"  cx="140" cy="70"  r="3.5"/>
    <circle class="dot dt8"  cx="201" cy="105" r="3.5"/>
    <circle class="dot dt9"  cx="201" cy="175" r="3.5"/>
    <circle class="dot dt10" cx="140" cy="210" r="3.5"/>
    <circle class="dot dt11" cx="79"  cy="175" r="3.5"/>
    <circle class="dot dt12" cx="79"  cy="105" r="3.5"/>
    <circle class="dot dt13" cx="140" cy="140" r="3"/>
  </g>

  <circle class="glow-center" cx="140" cy="140" r="16" fill="url(#cg)" filter="url(#gf)"/>
  <circle cx="140" cy="140" r="4.5" fill="#FFFFFF" opacity="0.95" filter="url(#gf)"/>
</svg>

<h1>AKASHA</h1>
<p class="script">आकाश</p>
<p class="tagline">The only AI that tells you the truth.</p>
<p class="builder">Built by Panchtantra AI</p>

<div class="bar-wrap"><div class="bar-fill"></div></div>
<p class="init-text">Initialising</p>

</body>
</html>
    """, height=680, scrolling=False)

    time.sleep(4.5)
    st.session_state.animation_done = True
    st.rerun()
    st.stop()


# ════════════════════════════════════════════════════════════════════════════
# MAIN APP
# ════════════════════════════════════════════════════════════════════════════
st.markdown("""
<style>
  @import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500&display=swap');
  html,body,[class*="css"]{ font-family:'Inter',sans-serif; }
  .brand-header{ text-align:center; padding:1.5rem 0 0.5rem; }
  .brand-name  { font-size:2.6rem; font-weight:300; letter-spacing:0.12em;
                 color:#E05A00; margin:0; }
  .brand-script{ font-size:1rem; color:#9A8878; margin:0; }
  .brand-tag   { font-size:0.82rem; color:#9A8878; font-style:italic; margin-top:4px; }
  .chat-user   { background:#F0EDE8; border-radius:14px 14px 4px 14px;
                 padding:10px 14px; margin:6px 0; font-size:0.95rem;
                 max-width:80%; margin-left:auto; color:#1A1512; }
  .chat-akasha { background:#FFF8F2; border:1px solid #F0DDD0;
                 border-left:3px solid #E05A00; border-radius:14px 14px 14px 4px;
                 padding:10px 14px; margin:6px 0; font-size:0.95rem;
                 max-width:85%; color:#1A1512; }
  .meta-row    { font-size:0.7rem; color:#B0A090; margin-top:2px; padding-left:4px; }
  .mode-badge  { display:inline-block; font-size:0.75rem; font-weight:500;
                 padding:3px 12px; border-radius:99px; margin:0 4px; }
</style>
""", unsafe_allow_html=True)

PROFILE_OPTIONS = {
    "krisha": "🌸 Krisha (Girls' Girl Mode)",
    "jash": "🔥 Jash (Lilith, Queen of Hell)",
    "vedant": "🖋️ Vedant (Sophisticated & Cultured)",
    "shivansh": "⚡ Shivansh (Creator Admin)",
    "kartik": "⚖️ Kartik (Radical Honesty)",
    "yash": "⚖️ Yash (Radical Honesty)",
    "guest": "✦ Guest / General User",
}

if "current_user" not in st.session_state:
    st.session_state.current_user = "guest"

if "akasha" not in st.session_state:
    st.session_state.akasha        = AKASHAPipeline(user_id=st.session_state.current_user, use_real_models=True)
    st.session_state.last_emotion  = "neutral"
    st.session_state.last_mood     = {"warmth":0.7,"patience":0.9,"energy":0.75,"sharpness":0.6}
    st.session_state.whisper_model = None
    initial_greeting               = st.session_state.akasha.get_greeting()
    st.session_state.messages      = [{"role":"akasha","content":initial_greeting["response"],
                                        "emotion":"neutral","model":"akasha-system","via":"system"}]

profile_info = USER_PROFILES.get(st.session_state.current_user, USER_PROFILES["guest"])

st.markdown(f"""
<div class="brand-header">
  <p class="brand-name">AKASHA</p>
  <p class="brand-script">आकाश</p>
  <p class="brand-tag">The only AI that tells you the truth.</p>
  <div style="margin-top:10px;">
    <span class="mode-badge" style="background:rgba(255,208,96,0.12);color:#FFD060;border:1px solid rgba(255,208,96,0.3);font-size:0.82rem;padding:5px 14px;">
      Active Profile: <strong>{profile_info['display_name']}</strong> — {profile_info['tone_badge']}
    </span>
  </div>
</div>
""", unsafe_allow_html=True)
st.divider()

with st.sidebar:
    st.markdown(f"### {AKASHA_NAME}")
    st.caption(f"Built by {TEAM_NAMES} · {VERSION}")
    st.divider()

    st.markdown("**User Profile**")
    user_keys = list(PROFILE_OPTIONS.keys())
    curr_idx = user_keys.index(st.session_state.current_user) if st.session_state.current_user in user_keys else 6

    def on_user_change():
        selected_user = st.session_state.profile_select_box
        st.session_state.current_user = selected_user
        use_real = st.session_state.akasha.use_real if "akasha" in st.session_state else True
        st.session_state.akasha = AKASHAPipeline(user_id=selected_user, use_real_models=use_real)
        g = st.session_state.akasha.get_greeting()
        st.session_state.messages = [{"role":"akasha","content":g["response"],
                                      "emotion":"neutral","model":"akasha-system","via":"system"}]
        st.session_state.last_emotion = "neutral"

    st.selectbox(
        "Who is using AKASHA?",
        options=user_keys,
        index=curr_idx,
        format_func=lambda k: PROFILE_OPTIONS[k],
        key="profile_select_box",
        on_change=on_user_change,
        help="Switch user profiles to adapt AKASHA's tone, persona, and memory."
    )
    st.caption(f"_{profile_info['short_desc']}_")
    st.divider()

    mode = st.radio("Input mode", ["Text","Voice"], horizontal=True)
    st.divider()
    st.markdown("**Mood state**")
    mood = st.session_state.last_mood
    st.markdown("Warmth");   st.progress(mood["warmth"])
    st.markdown("Energy");   st.progress(mood["energy"])
    st.markdown("Patience"); st.progress(mood["patience"])
    st.divider()
    st.markdown(f"Last emotion: **{st.session_state.last_emotion.upper()}**")
    st.divider()
    real = st.toggle("Real AI (Ollama)", value=True)
    if real != st.session_state.akasha.use_real:
        st.session_state.akasha   = AKASHAPipeline(user_id=st.session_state.current_user, use_real_models=real)
        g = st.session_state.akasha.get_greeting()
        st.session_state.messages = [{"role":"akasha","content":g["response"],
                                       "emotion":"neutral","model":"akasha-system","via":"system"}]
    if st.button("Reset mood"):
        st.session_state.akasha.mood.reset()
        st.session_state.last_mood = {"warmth":0.7,"patience":0.9,"energy":0.75,"sharpness":0.6}
        st.success("Mood reset.")
    st.divider()
    st.caption(f"AKASHA · {profile_info['tone_badge']} · आकाश")

EC = {"sad":("#E8F4FD","#1558A0"),"happy":("#EAF5EE","#1D7A50"),
      "angry":("#FAECE7","#C43A1A"),"anxious":("#FFF8EC","#9A6000"),
      "sarcasm":("#F5F3F0","#5A5550"),"rude":("#FAECE7","#C43A1A"),
      "neutral":("#F5F3F0","#6B6660")}
def eb(e):
    bg,fg=EC.get(e,("#F5F3F0","#6B6660"))
    return f'<span class="mode-badge" style="background:{bg};color:{fg}">{e.upper()}</span>'

for msg in st.session_state.messages:
    if msg["role"]=="user":
        icon="🎤" if msg.get("via")=="voice" else "💬"
        st.markdown(f'<div class="chat-user">{icon} {msg["content"]}</div>',unsafe_allow_html=True)
    else:
        st.markdown(f'<div class="chat-akasha">{msg["content"]}</div>'
                    f'<div class="meta-row">AKASHA · {eb(msg.get("emotion","neutral"))} · {msg.get("model","—")}</div>',
                    unsafe_allow_html=True)

if mode=="Text":
    prompt = st.chat_input("Talk to AKASHA in Hindi or English...")
    if prompt:
        st.session_state.messages.append({"role":"user","content":prompt,"via":"text"})
        with st.spinner("AKASHA is thinking..."):
            r = st.session_state.akasha.chat(prompt)
        st.session_state.last_emotion = r["emotion"]
        st.session_state.last_mood    = r["mood"]
        st.session_state.messages.append({"role":"akasha","content":r["response"],
            "emotion":r["emotion"],"model":r["model"],"via":"text"})
        st.rerun()
else:
    st.markdown('<div style="text-align:center;padding:1rem 0">'
                '<span class="mode-badge" style="background:#E8F4FD;color:#1558A0">🎤 Voice Mode</span>'
                '</div>', unsafe_allow_html=True)
    st.markdown("#### Upload audio file")
    uploaded = st.file_uploader("Upload .wav or .mp3", type=["wav","mp3","m4a","ogg","webm"],
                                label_visibility="collapsed")
    if uploaded and st.button("🎤 Transcribe + Chat", type="primary"):
        with st.spinner("Transcribing..."):
            try:
                import whisper
                if st.session_state.whisper_model is None:
                    st.session_state.whisper_model = whisper.load_model("medium")
                tmp = tempfile.NamedTemporaryFile(
                    suffix=os.path.splitext(uploaded.name)[1] or ".wav", delete=False)
                tmp.write(uploaded.read()); tmp.close()
                rw = st.session_state.whisper_model.transcribe(tmp.name, fp16=False)
                text = rw["text"].strip(); lang = rw.get("language","unknown")
                try: os.unlink(tmp.name)
                except: pass
                if not text or len(text)<2:
                    st.error("Could not understand. Speak clearly.")
                else:
                    st.success(f"Heard ({lang}): **{text}**")
                    st.session_state.messages.append({"role":"user","content":text,"via":"voice"})
                    with st.spinner("AKASHA is thinking..."):
                        ra = st.session_state.akasha.chat(text)
                    st.session_state.last_emotion = ra["emotion"]
                    st.session_state.last_mood    = ra["mood"]
                    st.session_state.messages.append({"role":"akasha","content":ra["response"],
                        "emotion":ra["emotion"],"model":ra["model"],"via":"voice"})
                    st.rerun()
            except ImportError: st.error("Run: pip install openai-whisper")
            except Exception as e: st.error(f"Error: {e}")
    st.divider()
    st.markdown("#### Real-time mic — terminal:")
    st.code("python voice/voice_pipeline.py", language="bash")
    st.divider()
    pv = st.chat_input("Or type here...")
    if pv:
        st.session_state.messages.append({"role":"user","content":pv,"via":"text"})
        with st.spinner("AKASHA is thinking..."):
            rv = st.session_state.akasha.chat(pv)
        st.session_state.last_emotion = rv["emotion"]
        st.session_state.last_mood    = rv["mood"]
        st.session_state.messages.append({"role":"akasha","content":rv["response"],
            "emotion":rv["emotion"],"model":rv["model"],"via":"text"})
        st.rerun()
