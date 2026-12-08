# From chatbot to agent: a feature roadmap for AKASHA (research notes, 8 Dec 2026)

Scope: what research and industry call an "agent" (as opposed to a chatbot); OS/computer-use agents and their benchmarks; Microsoft's agentic-Windows plumbing; proactive and personal agents; which features add the most depth per week; an assessment of the team's 5 ideas; local models for an RTX 5050 (8 GB) laptop; and how to evaluate rigorously. Gesture control is out of scope.

Source-quality legend used below: **[primary]** = paper, official docs or vendor page; **[vendor-claim]** = the model maker's own benchmark; **[aggregator]** = third-party leaderboard or news, not checked against the official board. Dates are given where a result could be stale.

---

## 1. Agent vs chatbot, and the state of OS / computer-use agents

### Takeaway
In the research literature, an "agent" observes an environment, plans several steps, acts through tools or the GUI, **checks the resulting state**, and recovers from failure. Success is scored by whether the OS reached the goal state, not by how good the reply sounds. AKASHA already has real tools, a safety policy and an honesty guard. What it lacks is a generic observe→act→verify loop over arbitrary apps, multi-step planning with re-planning, and a measured success rate on a fixed task suite. Those gaps are why it read as "a chatbot with features". Even the best Windows agents with GPT-4o/o1-class models scored only about 20–33% on Windows benchmarks in 2025. A student team should therefore scope generic UI control to a few apps and use the accessibility tree (UIA) first, not pixels.

### Cited findings
**Definitions and paradigm**
- Anthropic separates *workflows* (LLMs and tools orchestrated through predefined code paths) from *agents* (the LLM dynamically directs its own process and tool use). It recommends the simplest pattern that works. — [Anthropic, "Building effective agents" (Dec 2024)](https://www.anthropic.com/engineering/building-effective-agents) [primary]
- The Proactive Agent paper calls the usual paradigm *reactive*: agents passively receive user queries and then respond. *Proactive* agents instead infer tasks from observations of the environment and offer help unprompted. — [Lu et al., arXiv 2410.12361, ICLR 2025](https://arxiv.org/html/2410.12361v3) [primary]

**Benchmarks and current success rates**
- **Windows Agent Arena (WAA)** (Microsoft, NeurIPS 2024 workshop / ICML 2025): the Navi agent scored 19.5% on Windows tasks against 74.5% for unassisted humans. Its best configuration combined Set-of-Marks prompting with the Windows accessibility tree and pixel-based element detectors. The repo also ships "Navi_open", which uses only open-source models. — [WAA paper arXiv 2409.08264](https://arxiv.org/html/2409.08264v1); [WAA site](https://microsoft.github.io/WindowsAgentArena); [ICML 2025](https://proceedings.mlr.press/v267/bonatti25a.html) [primary]
- **UFO2 "Desktop AgentOS"** (Microsoft, arXiv 2504.14603, Apr 2025). Its architecture: a HostAgent that splits requests and launches apps; per-app AppAgents (ReAct loop plus app-specific APIs); hybrid control detection that merges Windows UI Automation (UIA) with OmniParser-v2 vision detections; a "Puppeteer" that prefers native APIs and falls back to GUI actions; speculative multi-action execution validated by UIA checks; a Picture-in-Picture virtual desktop (RDP loopback) so the agent doesn't take over the user's session; and a "knowledge substrate" that retrieves from help docs and summarised past successful runs. — [UFO2 arXiv HTML](https://arxiv.org/html/2504.14603v2) [primary]
- UFO2 results (Table 1): UFO2 + o1 reached **30.5% on WAA** and **32.7% on OSWorld-W**; UFO2 + GPT-4o reached 27.9% / 28.6%. Baselines: Operator 20.8% / 14.3%, Agent S (GPT-4o) 18.2% / 12.2%, NAVI (GPT-4o) 13.3% / 10.2%. The paper evaluates no open or small models. — [UFO2 arXiv](https://arxiv.org/html/2504.14603v2) [primary]
- UFO2 ablations (useful templates for AKASHA):
  - **Detection:** with GPT-4o, UIA-only scored 23.4% on WAA, OmniParser-only 26.6% and hybrid 26.6%. On OSWorld-W, hybrid matched UIA (22.4%) and beat OmniParser-only (14.3%).
  - **Help documents:** raised WAA from 23.4% to 26.6%.
  - **GUI+API:** on Office tasks, GPT-4o rose from 16.3% to 22.4% and o1 from 16.3% to 24.5%.
  - **Speculative multi-action:** cut average steps (GPT-4o on OSWorld-W: 13.3 → 7.4) at about the same success rate.
  — [UFO2 arXiv](https://arxiv.org/html/2504.14603v2) [primary]
- **OSWorld top scores, late 2026 (unverified, conflicting):**
  - A DEV Community post says an agent called InAgent reached 90.2% in July 2026, and Yutori's OSWorld-Verified board lists it at the top.
  - A June 2026 news piece says Anthropic models led OSWorld-Verified at roughly 83–85%.
  - Other aggregator pages are stale (one still lists CoAct-1 at 60.76% as SOTA as of Feb 2026).
  - A harder **OSWorld 2.0** exists, with top claimed scores around 63–73%.
  - Treat all of these as aggregator claims; the coordinator should check the official OSWorld site before quoting a number.
  — [DEV Community/InAgent](https://dev.to/gentic_news/inagent-hits-902-on-osworld-first-agent-past-90-1pc5); [cryptobriefing](https://cryptobriefing.com/computer-use-agents-85-percent-osworld-benchmark/); [Codesota](https://www.codesota.com/benchmark/osworld); [steel.dev OSWorld 2.0](https://leaderboard.steel.dev/leaderboards/osworld-2.md); [Epoch AI OSWorld 2](https://epoch.ai/benchmarks/osworld-2) [aggregator]
- **Small open computer-use models (local-scale):**
  - UI-TARS-1.5-7B scores 27.5% on OSWorld at 100 steps, against 42.5% for the full UI-TARS-1.5 (ByteDance's table). Yutori's community board reports 27.4%.
  - OpenCUA-7B scores 26.6% (100 steps) / 28.2% (50 steps); OpenCUA-32B scores 34.8%.
  - GUI-Owl-1.5 (Qwen3-VL-based) reports 56.5% on OSWorld-Verified, but for its larger variants.
  - No OSWorld score was found for Qwen3-VL-8B.
  — [UI-TARS GitHub mirror](https://github.com/ai-tools/UI-TARS); [Yutori OSWorld-Verified](https://yutori.com/leaderboards/osworld-verified.md); [GUI-Owl-1.5 arXiv 2602.16855](https://arxiv.org/html/2602.16855) [primary/aggregator mix]
- **Microsoft Fara-7B** (Nov 2025; Qwen2.5-VL base; screenshots in, coordinates out) scored 73.5% on WebVoyager, against 66.4% for UI-TARS-1.5-7B and 65.1% for GPT-4o prompted as a CUA. It averages about 16 steps per task against about 41 for UI-TARS-1.5-7B. Microsoft says the small size lets CUA models run on-device. Caveat: Microsoft removed about 48 impossible tasks and re-dated about 50 others. — [Fara-7B, Microsoft Research](https://www.microsoft.com/en-us/research/blog/fara-7b-an-efficient-agentic-model-for-computer-use/); [arXiv 2511.19663](https://arxiv.org/abs/2511.19663) [primary]
- **Fara1.5** (published 21 May 2026; weights on Hugging Face under MIT since 22 Jul 2026):
  - Sizes 4B / 9B / 27B, built on Qwen3.5.
  - WebVoyager 80.8 / 86.6 / 88.6; Online-Mind2Web 57.3 / 63.4 / 72.3.
  - **Browser-only**: desktop apps are listed as future work.
  - Ollama and Foundry Local availability is not mentioned.
  — [Microsoft Research, Fara1.5](https://www.microsoft.com/en-us/research/articles/fara1-5-computer-use-agent) [primary]

**UIA (accessibility tree) vs pixels: tools a Python team can use today**
- **Windows-MCP** (CursorTouch, MIT): an open-source MCP server that gives an LLM keyboard/mouse actions and window/UI-state capture. The project says it uses no traditional computer vision or fine-tuned models and "works with any LLMs". It has a local mode and an optional remote/cloud proxy mode. — [Windows-MCP README](https://raw.githubusercontent.com/CursorTouch/Windows-MCP/main/README.md); [PyPI windows-mcp](https://pypi.org/project/windows-mcp/0.8.1/) [primary]
- Other UIA MCP servers: `uiautomation-mcp` (.NET, native AOT); `windows-gui-mcp` (semantic UIA instead of coordinate clicks, with each action verified afterwards); and the screenshot-based `sbroenne/mcp-windows`. — [uiautomation-mcp](https://github.com/locomorange/uiautomation-mcp); [windows-gui-mcp](https://pypi.org/project/windows-gui-mcp/); [mcp-windows](https://github.com/sbroenne/mcp-windows) [primary]

### Inferences
- The evaluators' criticism maps onto the agent literature. AKASHA is mostly a *workflow* system in Anthropic's sense: regex intents plus single-shot tool calls over 47 hand-written tools. Three additions would let it qualify as an agent:
  - (a) a generic **observe (UIA tree) → act → verify state → re-plan** loop that works on apps no one wrote a tool for;
  - (b) **multi-step plans** shown live in the UI, with recovery;
  - (c) a **measured success rate**.
- Pixel-only control with a 7B local model is not realistic for reliability: UI-TARS-1.5-7B and OpenCUA-7B sit at about 27% on OSWorld even with 100 steps. UFO2's ablation says UIA alone gets most of the benefit on Windows, with vision recovering custom controls. AKASHA should be UIA-first, with qwen2.5vl/Qwen3.5 vision as a fallback that grounds by asking "which numbered element?" over a Set-of-Marks screenshot.
- Scope it: instead of "any app", pick 5–8 apps (Settings, File Explorer, Notepad, Calculator, VS Code, Chrome/Edge, WhatsApp Desktop, Spotify or YouTube in a browser). Report the per-app success rate honestly. A 40–60% local rate on a curated suite is defensible when the published WAA SOTA with o1 is about 30% on a broader suite.

### Gaps
- No verified official OSWorld-Verified or WAA leaderboard snapshot for Dec 2026. The Yutori leaderboard fetch returned no data, and aggregator figures conflict and name models I could not verify.
- Agent S / S2 / S3, OS-Copilot/FRIDAY, Cradle, OmniParser v2 and ShowUI: no current numbers were verified in this session. Primary papers to cite: [Agent S arXiv 2410.08164](https://arxiv.org/abs/2410.08164), [Agent S2 arXiv 2504.00906](https://arxiv.org/abs/2504.00906), [OS-Copilot arXiv 2402.07456](https://arxiv.org/abs/2402.07456), [Cradle arXiv 2403.03186](https://arxiv.org/abs/2403.03186), [ShowUI arXiv 2411.17465](https://arxiv.org/abs/2411.17465), [OSWorld arXiv 2404.07972](https://arxiv.org/abs/2404.07972). Their headline numbers should be read from the papers before they are quoted.
- No public WAA number for a fully local, ≤8 GB VRAM agent was found.

---

## 2. Microsoft's "agentic OS": what a third-party local agent can plug into

### Takeaway
At Ignite 2025 (18 Nov 2025) Microsoft put **native MCP on Windows** into public preview: an On-Device Registry of "agent connectors" (MCP servers), a Windows-managed MCP proxy, and built-in File Explorer and System Settings connectors. These are opt-in, experimental and preview-only. For AKASHA the right move is to **speak MCP** (as a client, and by exposing its own tools as an MCP server), so it is "agentic-Windows ready" without depending on preview features for a demo.

### Cited findings
- **Native MCP (public preview):**
  - The Windows On-Device Registry (ODR) stores agent connectors (MCP servers); developers can register local and remote connectors.
  - All agent↔connector calls go through a Windows MCP proxy that handles authentication, authorisation and audit logging.
  - Connectors are packaged as MSIX or MCP Bundles (MCPB).
  — [Windows Developer Blog, Ignite 2025](https://blogs.windows.com/windowsdeveloper/2025/11/18/ignite-2025-furthering-windows-as-the-premier-platform-for-developers-governed-by-security/) [primary]
- **Built-in connectors (preview):**
  - File Explorer: manage, organise and retrieve local files with user consent; natural-language search requires a **Copilot+ PC**.
  - System Settings: e.g. switching light/dark mode.
  — [Windows Developer Blog](https://blogs.windows.com/windowsdeveloper/2025/11/18/ignite-2025-furthering-windows-as-the-premier-platform-for-developers-governed-by-security/) [primary]
- **Agent Workspace** (private preview at Ignite): a policy-controlled, auditable separate desktop where agents use software without disrupting the user. **Agent ID** gives agents their own identity so their actions can be audited.
  - Experimental agentic features are **off by default**, under Settings › System › AI components › Agent tools.
  - Windows asks for consent the first time an agent accesses a sensitive resource.
  — [Windows Developer Blog](https://blogs.windows.com/windowsdeveloper/2025/11/18/ignite-2025-furthering-windows-as-the-premier-platform-for-developers-governed-by-security/); [Microsoft Support: Experimental agentic features](https://support.microsoft.com/en-us/windows/ai/ai-features/experimental-agentic-features) [primary]
- **Runtimes:** Windows ML is generally available (custom models across CPU, GPU and NPU). "Microsoft Foundry on Windows" (formerly Windows AI Foundry) includes inbox AI APIs and Foundry Local (a catalogue of optimised open models). New AI APIs in preview: video super-resolution, SDXL image generation and app content search. — [Windows Developer Blog](https://blogs.windows.com/windowsdeveloper/2025/11/18/ignite-2025-furthering-windows-as-the-premier-platform-for-developers-governed-by-security/) [primary]
- **App Actions:** at Build 2025, reporting said Windows App Actions would use MCP on Windows 11. — [Windows Central, Build 2025](https://www.windowscentral.com/software-apps/windows-11/windows-11-model-context-protocol-mcp-ai-announcement-build-2025) [aggregator]
- **Copilot Actions / Agent Workspace** rolled out gradually to Windows Insiders. Enabling them creates a separate agent account on the device. — [Microsoft Support](https://support.microsoft.com/en-us/windows/ai/ai-features/experimental-agentic-features) [primary]
- **Public reaction:** In Nov 2025 Windows president Pavan Davuluri's "agentic OS" post drew a strong user backlash over control, privacy, stability and hardware requirements. He replied that the team "has work to do". — [The Register, 17 Nov 2025](https://www.theregister.com/2025/11/17/windows_agentic_os_feedback/); [Tom's Hardware](https://www.tomshardware.com/software/windows/windows-boss-posts-lacklustre-response-to-agentic-os-backlash) [aggregator]

### Inferences
- AKASHA already mirrors Microsoft's own design principles: a per-action policy (safe/confirm/admin/blocked), an audit log, consent prompts, and refusing to run programs without confirmation. This is a strong framing for evaluators: "we implemented, on a student laptop, the same trust model Microsoft announced for agentic Windows — agent identity, audited tool calls through a policy gateway, consent on first sensitive access". The backlash shows that user trust and control are the hard problems, which makes the honesty guard and audit log *research contributions*, not just add-ons.
- Concrete plug-in points, in order of practicality:
  - (1) An MCP **client** inside AKASHA so it can call Windows-MCP or any MCP server.
  - (2) Expose AKASHA's 47 tools as an MCP **server**, so other agents (Claude Desktop, VS Code, Copilot) can use them through AKASHA's safety policy.
  - (3) Optionally register with the ODR if the PC's build has agentic features enabled.
- Do not depend on Copilot+ features: an RTX 5050 laptop is not necessarily a Copilot+ PC.

### Gaps
- Exact Windows build or Insider channel needed for the ODR / MCP proxy on this PC, and whether these features reached GA during 2026: not found.
- What Microsoft announced at Build 2026 or Ignite 2026 about agentic Windows was not covered by these searches (they surfaced Ignite 2025 material only).
- A public API for third-party use of App Actions: not confirmed.

---

## 3. Proactive and personal agents (proactivity, memory, learning routines, personal RAG)

### Takeaway
Three research threads map directly onto AKASHA's roadmap: **proactivity** (ProactiveBench, ICLR 2025), **structured long-term memory** (MemGPT/Letta, Mem0, A-MEM) and **workflow/routine induction from trajectories or demonstrations** (Agent Workflow Memory, ICML 2025; UFO2's knowledge substrate). Each comes with an evaluation method a student team can copy at small scale.

### Cited findings
- **ProactiveBench** (Lu et al., ICLR 2025):
  - 233 test events across 12 scenarios (coding, writing, daily life), with up to 6,790 training events.
  - Off-the-shelf LLaMA-3.1-8B-Instruct scored 55.06% F1 at proactively offering help (v3 of the paper; v1 reported 44.78%).
  - A model fine-tuned on ProactiveBench reached 66.47% F1.
  - A reward model acts as an automatic judge of proactiveness. Code and data: github.com/thunlp/ProactiveAgent.
  — [arXiv 2410.12361v3](https://arxiv.org/html/2410.12361v3); [ICLR 2025 proceedings](https://proceedings.iclr.cc/paper_files/paper/2025/hash/75c37811e830bf029584b1c6fac17726-Abstract-Conference.html) [primary]
- **Mem0** (arXiv 2504.19413, Apr 2025): extracts and updates salient facts instead of replaying full context. On LOCOMO it reports **91% lower p95 latency** and **>90% token savings** against full-context, and beats other memory systems across single-hop, temporal, multi-hop and open-domain questions. Mem0's later vendor page claims LoCoMo 92.5 with <7,000 tokens per retrieval call, against 25,000+ for full-context (vendor-claim; not the paper). — [Mem0 arXiv](https://arxiv.org/html/2504.19413v1); [mem0.ai/research](https://mem0.ai/research) [primary / vendor-claim]
- **Agent Workflow Memory** (Wang, Mao, Fried, Neubig; ICML 2025):
  - Induces reusable *workflows* (a text description plus a series of steps) from agent action trajectories, stores them in memory and uses them to guide later tasks.
  - Can run *offline* from canonical examples.
  - Evaluated on WebArena and Mind2Web, where it improved generalisation to new tasks and websites.
  — [AWM arXiv 2409.07429](https://arxiv.org/html/2409.07429v1); [ICML 2025](https://proceedings.mlr.press/v267/wang25bx.html) [primary]
- Later work distils trajectories into skill hierarchies (SkillX) or learnable memory skills (MemSkill, arXiv 2602.02474). — [MemSkill arXiv](https://arxiv.org/html/2602.02474v1) [primary]
- **UFO2's knowledge substrate** retrieves from help documents and *summarised successful past runs* without retraining. With GPT-4o on WAA, self-experience raised success from 23.4% to 26.6%. With o1 it lowered WAA success (25.3% → 20.8%), unexplained. Learning from experience is not a free win, so measure it. — [UFO2 arXiv](https://arxiv.org/html/2504.14603v2) [primary]

### Inferences
- **Proactivity done right:** AKASHA's screen watcher ("need help with your code?") is a single hard-coded proactive trigger. Generalise it into an event bus (battery < 20% while a doc is unsaved, CPU temperature high, download finished, reminder due, the same error dialog seen twice, a WhatsApp message from a starred contact) plus a policy that decides *whether* to interrupt. Log accept/dismiss/ignore so you can report a **suggestion acceptance rate** and a **false-interruption rate**, the same framing as ProactiveBench's F1.
- **Memory:** ChromaDB similarity recall is "RAG over chat logs". A Mem0-style layer (extract atomic facts → ADD/UPDATE/DELETE/NOOP against existing facts → recall with timestamps), with a UI where the user sees and edits what AKASHA "knows", is a well-scoped one-week upgrade. Evaluate it with a 30–50 question LoCoMo-style test built from your own multi-session chats. MemGPT/Letta's OS-style tiered memory ([MemGPT arXiv 2310.08560](https://arxiv.org/abs/2310.08560)) and A-MEM's Zettelkasten-style linked notes ([A-MEM arXiv 2502.12110](https://arxiv.org/abs/2502.12110)) are the background to cite. Their claims were not re-verified in this session.
- **Routines / programming by demonstration:** the team's teach-by-voice idea is the voice-authored counterpart of AWM's "workflow" object (description + steps). A second, demonstration-based path fits naturally: "watch me do it", recording UIA events (focused window, invoked control names, typed text) and abstracting them into a parameterised workflow. This turns a feature into a research question: do induced routines raise the success rate and cut steps on repeat tasks?
- **Personal local RAG over files:** AKASHA can already answer from a single named document. Indexing a chosen folder (Documents, college notes) with embeddings plus BM25, with answers that **cite file and page**, is a standard, high-value, low-risk upgrade. It fits the honesty theme by reusing the "The document doesn't say" behaviour.

### Gaps
- No 2026 follow-up to ProactiveBench focused on desktop or Windows was found in this session.
- No head-to-head Mem0 vs A-MEM vs Letta result on the same benchmark was retrieved.
- No published system that learns Windows desktop routines by voice was found; this may be a genuine novelty, but it is unconfirmed.

---

## 4. Which features add the most "depth" per week of work (ranked)

### Takeaway
The highest-leverage items are not new tools. They are (1) an **evaluation harness with a fixed task suite and ablations**, (2) a **generic UIA-based observe→act→verify loop** for a handful of apps, (3) **visible multi-step planning with re-planning**, and (4) **routines taught by voice or demonstration**. Together they let the team say "agent" with numbers behind it. Email/calendar, NPU use and MCP-registry integration are lower-value per week for this team.

### Cited findings (evidence used for the ranking)
- Even big-model desktop agents reach only about 20–33% on WAA / OSWorld-W, and UIA alone delivers most of UFO2's detection benefit on Windows. — [UFO2 arXiv](https://arxiv.org/html/2504.14603v2) [primary]
- Speculative multi-action execution validated by UIA checks cuts steps by up to about 51% at the same success rate. Verification per action is the key engineering idea. — [UFO2 arXiv](https://arxiv.org/html/2504.14603v2) [primary]
- UIA-only MCP servers exist that "work with any LLM", so a text-only 7–9B model can drive apps through the accessibility tree. — [Windows-MCP](https://raw.githubusercontent.com/CursorTouch/Windows-MCP/main/README.md) [primary]
- Workflow induction improves agents on new tasks (AWM, ICML 2025). — [AWM](https://arxiv.org/html/2409.07429v1) [primary]
- Proactive help has a published benchmark and metric (F1 on accepted proactive suggestions). — [ProactiveBench](https://arxiv.org/html/2410.12361v3) [primary]
- Fact-based memory cuts latency by 91% (p95) and tokens by >90% against full-context. — [Mem0](https://arxiv.org/html/2504.19413v1) [primary]
- Windows native MCP is preview, opt-in and partly Copilot+-gated. — [Windows Developer Blog](https://blogs.windows.com/windowsdeveloper/2025/11/18/ignite-2025-furthering-windows-as-the-premier-platform-for-developers-governed-by-security/) [primary]

### Inferences: impact vs effort ranking (team of ~3–4, one laptop)

| # | Feature | Academic "depth" | User value | Effort | Notes |
|---|---|---|---|---|---|
| 1 | **AKASHA-Bench + eval harness + ablations** (see §7) | Very high | Indirect | 1–1.5 wk | Builds on `live_test.py`'s 30 scenarios; checks OS state, not reply text. The single biggest step from "project" to "research". |
| 2 | **Generic UI agent loop (UIA-first, vision fallback)** for 5–8 apps | Very high | High | 2–3 wk | pywinauto/`uiautomation`, or Windows-MCP as a component. Read the tree → LLM picks element id + action → execute → re-read to verify → re-plan. Visible in the live panel. |
| 3 | **Planner/executor with verification and recovery** (plan shown as a checklist; each step ✓/✗) | High | High | 1–2 wk | Builds on the existing `_multi_commands`; adds state checks and "replan on failure". Evaluate with the step count and recovery rate. |
| 4 | **Routines: teach by voice (NL → JSON DSL) + by demonstration (record UIA events)** | High (novel combo) | Very high | 1.5–2 wk | See idea #2 in §5. Precedent research: AWM. |
| 5 | **Proactive event bus + interruption policy + acceptance logging** | High | High | 1–1.5 wk | Generalises the screen watcher; absorbs "system feelings". |
| 6 | **Personal knowledge base over chosen folders** (hybrid search, cited answers) | Medium | Very high | ~1 wk | ChromaDB is already present; reuse `answer_from_text`. |
| 7 | **MCP client + AKASHA-as-MCP-server** | Medium-high (standards) | Medium | ~1 wk | Shows extensibility; aligns with Windows' MCP direction; the policy gate wraps external tools. |
| 8 | **Structured long-term memory (Mem0-style) + "what I know about you" editor** | Medium-high | High | ~1 wk | Measurable with a small multi-session QA set. |
| 9 | **Model upgrade** (Qwen3.5 4B/9B as one multimodal model) | Medium | High (quality/latency) | 2–4 days | See §6; re-run the bench before and after. |
| 10 | **Offline Indic speech** (IndicConformer ASR; Indic TTS) | Medium | High for Indian users | 1–2 wk | A prerequisite for the translator idea. |
| 11 | Email/calendar (Outlook COM or Google APIs) | Low-medium | Medium | 1–2 wk | OAuth/consent friction; adds tools, not agentic depth. |
| 12 | NPU use (Windows ML / Foundry Local) | Low | Low | 1–2 wk | Only if the laptop has an NPU; the RTX 5050 GPU is the better target. |

### Gaps
- The effort estimates are my engineering judgement, not sourced figures.
- Whether this laptop's CPU has an NPU (Intel Core Ultra / Ryzen AI) is unknown, so the NPU recommendation is conditional.

---

## 5. Assessment of the team's 5 ideas

### Takeaway
**#2 teach-by-voice routines** is the strongest idea: novel in the voice-to-validated-DSL form, high user value, measurable. **#5 live translator** has the highest user value in India but is the most compute-heavy, and Samsung already ships Gujarati interpretation on phones, so frame it as *offline, on-PC*. **#1 system feelings, #3 personality modes and #4 diary** are cheap but read as cosmetic unless tied to actions, memory transparency or evaluation. Fold #1 into the proactive monitor and #4 into a "what I did / what I learned" memory review.

### Cited findings
- **Translator precedent:** Samsung added Gujarati (and Filipino) to Galaxy AI on 30 Oct 2025 (22 languages), including Live Translate and Interpreter; Gujarati packs are downloaded in Settings. A later Samsung newsroom item lists Live Translate at 24 languages. — [SamMobile, 30 Oct 2025](https://www.sammobile.com/news/samsung-galaxy-ai-adds-support-for-2-new-languages-for-a-total-of-22/); [Samsung PH newsroom](https://news.samsung.com/ph/galaxy-ai-expands-support-to-22-languages); [Samsung Global newsroom](https://news.samsung.com/global/samsung-expands-language-support-across-ai-experiences-on-galaxy) [primary/aggregator]
- **Open building blocks for an offline Gujarati/Hindi↔English translator:**
  - **ASR:** AI4Bharat `indic-conformer-600m-multilingual`, a 600M Conformer (hybrid CTC + RNNT) covering 22 languages; the Hugging Face card is gated behind accepting its conditions. There is also a 120M Gujarati-only IndicConformer. A third-party benchmark (SraVaani 1.0) measured IndicConformer at **19.0 WER on Gujarati**, similar to Gemini 3 Flash (19.1) and Sarvam Saaras v3 (19.5).
  - **MT:** IndicTrans2 covers all 22 scheduled languages (Gujarati = `guj_Gujr`); distilled En↔Indic models are about 200M (Indic-Indic 320M) with 1.5× throughput; MIT licence; loaded via Transformers with `trust_remote_code`, tokenizer in IndicTransToolkit.
  - **TTS:**
    - Indic Parler-TTS: a fine-tuned Parler-TTS Mini trained on 1,806 h, covering 20 Indic languages plus English, MIT licence.
    - IndicF5: 11 Indian languages including Gujarati and Hindi, trained on 1,417 h, MIT licence.
  — [HF indic-conformer](https://huggingface.co/ai4bharat/indic-conformer-600m-multilingual); [AIKosh Gujarati IndicConformer](https://aikosh.indiaai.gov.in/home/models/details/ai4bharat_indicconformer_automatic_speech_recognition_asr_model_for_gujarati.html); [SraVaani 1.0 arXiv 2608.08235](https://arxiv.org/pdf/2608.08235); [IndicTrans2 HF dist-200M](https://huggingface.co/ai4bharat/indictrans2-en-indic-dist-200M); [IndicTrans2 GitHub](https://github.com/AI4Bharat/IndicTrans2); [IndicTrans2 arXiv 2305.16307](https://arxiv.org/pdf/2305.16307); [Indic Parler-TTS collection](https://huggingface.co/collections/ai4bharat/indic-parler-tts); [AIKosh Indic Parler-TTS](https://aikosh.indiaai.gov.in/home/models/details/ai4bharat_indic_parler_tts_text_to_speech_model.html); [AIKosh IndicF5](https://aikosh.indiaai.gov.in/home/models/details/aibharat_indicf5.html) [primary]
- **Gemma 4 E2B/E4B** accept audio and do ASR and *speech-to-translated-text*, with clips limited to 30 s. The model card lists CoVoST (E4B 35.54) and FLEURS, but does not name Hindi or Gujarati. — [Gemma 4 model card](https://gemma.ai/models/gemma-4/model-card/) [primary]
- **Stock Whisper on Indic speech:** a 2026 Hugging Face blog reports zero-shot WER for base Whisper "routinely exceeds 100%" for Malayalam and sometimes for Hindi. Fine-tuned Whisper-turbo variants report about 11.9% average Hindi WER (self-reported). — [Vividh-ASR blog](https://huggingface.co/blog/adalat-ai/vividh-benchmark); [HEEP-Indic card](https://huggingface.co/bc7ec356/heep-indic/blob/main/README.md) [aggregator/self-reported]
- **Routines research basis:** AWM's workflow = description + steps, induced from trajectories, which improved generalisation. — [AWM](https://arxiv.org/html/2409.07429v1) [primary]
- **Diary research basis:** the "reflection" in Generative Agents (periodic higher-level summaries synthesised from memories) is the closest academic analogue. — [Park et al., arXiv 2304.03442](https://arxiv.org/abs/2304.03442) [primary; cited from background knowledge, not re-fetched]

### Inferences (per idea)
1. **"System feelings" (PC vitals → emotions).**
   - Feasibility: trivial, since the PAD mood vector and `status_report` already exist.
   - Novelty: low (affective-computing gimmick); user value: low on its own.
   - **Make it useful:** vitals become *reasons for proactive actions with consent* ("I'm running hot, 92 °C, and Chrome is using 3.1 GB; close the 14 background tabs?"). Measure whether suggestions are accepted. Keep the emotional wording as a presentation layer, togglable (people disliked intrusive AI in the Windows backlash, §2).
2. **Teach-by-voice routines.**
   - Feasibility: high. NL → JSON `{trigger, params, steps[]}` with Ollama's JSON/structured output; validate against the tool registry's schemas; run every step through `policy.decide()` *at definition time* (reject BLOCKED steps, mark CONFIRM steps); a dry run reads the plan back before saving; triggers are a phrase, a time, an app opening or an event (battery, Wi-Fi).
   - Precedents: Siri Shortcuts, Alexa Routines, Google Assistant Routines and Raycast (all GUI-built, cloud or app-specific; from general background, not re-verified here).
   - Novelty: voice-authored, policy-validated, locally run desktop routines, plus an optional *demonstration* mode (record UIA events), is a credible contribution.
   - Metrics: compile accuracy on 50 spoken routine descriptions (exact match of steps), execution success, and the unsafe-step catch rate.
   - **Top pick.**
3. **Personality modes (friend / teacher / strict / calm).**
   - Feasibility: trivial (prompt + TTS voice/rate + PAD baseline per mode). Novelty: low; ChatGPT and Copilot offer personality presets (background knowledge, not re-verified here).
   - Value: moderate for students ("teacher mode" explains step by step and quizzes).
   - Do it in a day, but don't present it as a headline feature. A small study with 5–10 users rating the modes would add rigour.
4. **AKASHA's diary.**
   - Feasibility: easy (a nightly job over the audit log, memories and mood history).
   - Risks: privacy (it writes down everything the user did) and hallucinated events in the narrative (an honesty-guard problem).
   - Better framing: a **"daily transparency report"**: what I did for you (from the audit log, not the LLM), what I learned about you (memories added; edit or delete), how my mood changed and why. Grounding it in logs turns a gimmick into a trust feature consistent with the honesty guard.
5. **Live translator (Gujarati/Hindi ↔ English, speech-to-speech).**
   - Feasibility: medium-hard on 8 GB. Cascade = IndicConformer (CPU/GPU) → IndicTrans2-dist-200M → Indic Parler-TTS/IndicF5. While the 7–9B LLM is loaded, VRAM is tight; unload the LLM in translator mode or run MT/ASR on the CPU. Realistic target: turn-based ("press to talk, each side"), about 2–5 s per turn, not simultaneous.
   - Novelty: low for phones (Samsung has had Gujarati since Oct 2025); moderate for an **offline, open-model, PC-based** cascade with a measured WER/BLEU/latency table per language pair.
   - Value: high in India (family members, government offices, Gujarati-English).
   - Good second choice if a team member owns it end-to-end.

### Gaps
- No verified offline Gujarati voice for Piper or Kokoro was found (Hindi exists for both, per community pages). — [Piper Hindi voices](https://huggingface.co/pronoobie/piper-voices-hindi); [Kokoro-TTS-Local](https://github.com/PierrunoYT/Kokoro-TTS-Local) [aggregator]
- Meta SeamlessStreaming / SeamlessM4T Gujarati speech-output support and its licence (CC-BY-NC for some checkpoints) were not verified in this session.
- No CPU latency figures for Indic Parler-TTS or IndicF5 on a laptop were found.
- Precedent details for Siri/Alexa/Google routines and the ChatGPT/Copilot personality presets were not re-fetched; they are general product knowledge.

---

## 6. Local models for an 8 GB-VRAM laptop (late 2026)

### Takeaway
The clear upgrade from qwen2.5:7b + qwen2.5vl:3b is the **Qwen3.5 small family** (released 2 Mar 2026). It comes in 0.8B/2B/4B/9B, is natively multimodal (text + image in one model), supports tools and thinking, has a 256K context and is **in Ollama**. Use `qwen3.5:9b` (6.6–7.6 GB, tight on 8 GB) or `qwen3.5:4b` (3.3–4.0 GB, leaving room for context and Whisper). One model could replace both of AKASHA's current models and end the model swapping. **Gemma 4 E4B** (Apr 2026, Apache 2.0, text+image+audio, native tool use) is the main alternative and is worth an A/B test, especially for audio. Both hallucinate a lot at small sizes, so AKASHA's honesty guard stays essential. For speech, stock Whisper is weak on Indic languages; AI4Bharat's IndicConformer and IndicTrans2 plus Indic Parler-TTS/IndicF5 are the open Indic stack.

### Cited findings
**Chat / tool-calling / vision LLMs**
- **Qwen3.5 small (0.8B, 2B, 4B, 9B)**, released 2 Mar 2026: early-fusion multimodal training, so the 4B and 9B understand images. Qwen reports **BFCL-V4 66.1** and **τ2-Bench 79.1** for Qwen3.5-9B. — [VentureBeat](https://venturebeat.com/technology/alibabas-small-open-source-qwen3-5-9b-beats-openais-gpt-oss-120b-and-can-run); [Gigazine, 3 Mar 2026](https://gigazine.net/gsc_news/en/20260303-qwen-3-5-small) [aggregator reporting vendor-claim]
- **Ollama library `qwen3.5`:** capabilities = vision, tools, thinking; 256K context; tags 0.8b (1.2–1.3 GB), 2b (2.7–3.1 GB), 4b (3.3–4.0 GB), **9b = latest (6.6–7.6 GB)**, 27b (17–20 GB), 35b and 122b; expanded to 201 languages and dialects. — [ollama.com/library/qwen3.5](https://ollama.com/library/qwen3.5) [primary]
- **Artificial Analysis:** Qwen3.5 9B and 4B are the most intelligent models in their size classes (under 10B). But Qwen3.5-4B scored −57 on AA-Omniscience with an **80% hallucination rate**, and the 9B was similarly poor. — [Artificial Analysis, 5 Mar 2026](https://artificialanalysis.ai/articles/qwen3-5-small-models) [independent]
- **Gemma 4** (blog dated 2 Apr 2026):
  - Sizes E2B, E4B, 12B Unified, 26B A4B (MoE), 31B; Apache 2.0; day-one Ollama support.
  - E4B = 4.5B effective (8B with embeddings) parameters, 128K context, text+image+audio input, "native support for structured tool use".
  - Benchmarks: τ2 avg E4B 42.2% (E2B 24.5%); MMLU-Pro E4B 69.4%; MMMLU E4B 76.6%.
  - Audio: ASR and speech-to-translated-text, 30 s clips.
  - Pre-trained on 140+ languages, "out-of-the-box" support for 35+; Hindi is not named.
  — [Gemma 4 model card](https://gemma.ai/models/gemma-4/model-card/); [Google blog](https://blog.google/innovation-and-ai/technology/developers-tools/gemma-4/); [HF Gemma-4-E4B](https://huggingface.co/google/Gemma-4-E4B) [primary]
- **BFCL** (Berkeley Function-Calling Leaderboard) V4 is the standard tool-calling benchmark and separates native function calling (FC) from prompt mode. V3 and V4 scores are not comparable. Third-party claims for small models (e.g. Phi-4-mini "low-to-mid 80s") are unverified. — [BFCL leaderboard](https://gorilla.cs.berkeley.edu/leaderboard.html); [Docker local tool-calling evaluation](https://www.docker.com/blog/local-llm-tool-calling-a-practical-evaluation/) [primary / practitioner]
- **Sarvam (India):**
  - Its 2026 generation includes 30B and 105B models that Sarvam said it would open-source.
  - Its hosted docs say `sarvam-105b` supports tool calling with 128K context, tuned for 22 Indian languages plus English.
  - Sarvam-M (24B, Mistral-Small base) is on Hugging Face.
  - All are too large for 8 GB VRAM at usable speed.
  - Inc42 notes that new open-weight releases often launch with broken chat templates or tool-calling parsers in inference frameworks.
  — [TechCrunch, 18 Feb 2026](https://techcrunch.com/2026/02/18/indian-ai-lab-sarvams-new-models-are-a-major-bet-on-the-viability-of-open-source-ai/); [Sarvam docs, open-source models](https://docs.sarvam.ai/api/getting-started/models/open-source.md); [Inc42](https://inc42.com/features/sarvam-ai-open-source-bet-faces-early-adoption-hurdles/) [primary/aggregator]
- **Computer-use specialists that fit locally:** Fara1.5-4B/9B (Qwen3.5 base, MIT, browser-only) and UI-TARS-1.5-7B (about 27.5% OSWorld). — see §1.

**Speech (STT/TTS) and translation**
- Stock Whisper on Indic: base-model zero-shot WER can exceed 100% for some Indic languages, sometimes even Hindi. The 2023 Vistaar benchmark reports IndicWhisper at 13.6 average Hindi WER. — [Vividh-ASR blog](https://huggingface.co/blog/adalat-ai/vividh-benchmark); [Vistaar GitHub](https://github.com/AI4Bharat/vistaar); [Vistaar arXiv 2305.15386](https://arxiv.org/pdf/2305.15386) [primary/aggregator]
- IndicConformer 600M (22 languages), IndicTrans2 (22 languages, MIT, distilled 200M), Indic Parler-TTS (20 Indic + English, MIT) and IndicF5 (11 languages incl. Gujarati): see §5 citations.
- **Kokoro:** CPU-friendly; sources disagree on language scope, but several list Hindi voices. Piper has a Hindi voice (rohan, medium) and runs CPU-only. Piper voice licences vary (many datasets are non-commercial). — [Kokoro-TTS-Local](https://github.com/PierrunoYT/Kokoro-TTS-Local); [developersdigest](https://www.developersdigest.tech/blog/kokoro-local-tts-cpu-friendly); [piper-voices-hindi](https://huggingface.co/pronoobie/piper-voices-hindi) [aggregator]

### Inferences: recommended stack (RTX 5050, 8 GB)

| Role | Now | Recommend (A/B on AKASHA-Bench) | Why |
|---|---|---|---|
| Agent/chat + tools | qwen2.5:7b | **qwen3.5:9b** (Q4, num_ctx ≈ 8–16K, thinking off for fast intents) or **qwen3.5:4b** for speed | Newer, vendor BFCL-V4 66.1, one model with vision |
| Vision | qwen2.5vl:3b | Same Qwen3.5 model (native vision) | Ends model swapping; may avoid the qwen2.5vl "@@@@" GPU bug (re-test) |
| Alternative | — | **gemma4:e4b** | Audio input; Apache 2.0; check tool-call reliability and Hindi |
| GUI grounding fallback | — | UIA tree first; Qwen3.5 Set-of-Marks second; UI-TARS-1.5-7B only as an experiment | 7B CUAs about 27% OSWorld |
| STT English/Hinglish | faster-whisper (CPU) | Keep (large-v3-turbo if CPU latency allows) | Proven on this PC |
| STT Hindi/Gujarati | — | IndicConformer 600M (or the 120M Gujarati model) | Indic-trained; Gujarati WER ~19 (third-party) |
| MT | LLM | IndicTrans2 distilled 200M | Purpose-built, MIT, small |
| TTS Indic | edge-tts/SAPI | Indic Parler-TTS or IndicF5 offline; edge-tts online | Gujarati voice offline |

- Caveat: the 9B at 6.6–7.6 GB leaves almost no VRAM for KV cache. Test `qwen3.5:9b` against `qwen3.5:4b` on latency and BFCL-style accuracy *on AKASHA's own 47-tool schemas*, rather than trusting leaderboards.
- Hallucination: the AA-Omniscience result (80% hallucination for Qwen3.5-4B) is a strong argument to keep, measure and publish the honesty guard's effect.

### Gaps
- No official BFCL V4 rows for qwen3.5:4b/9b, gemma4:e4b or phi-4-mini were verified; only the vendor claim for Qwen3.5-9B.
- No Hindi/Hinglish benchmark scores (e.g. MILU, [arXiv 2411.02538](https://arxiv.org/abs/2411.02538), or IndicGenBench) were found for Qwen3.5 or Gemma 4 small models. The team should measure Hinglish themselves.
- Whether Ollama has an official `gemma4:e4b` tag with audio input enabled (Ollama's audio support) was not confirmed.
- Qwen3-VL in Ollama, Llama 3.x and Phi-4-mini were not re-checked, since Qwen3.5 supersedes Qwen3-VL for this hardware.
- No verified Ollama release of Sarvam's 2026 models.
- No verified IndicWhisper vs whisper-large-v3-turbo zero-shot comparison on Hindi.

---

## 7. Rigour: how to evaluate AKASHA so it reads as a research/engineering project

### Takeaway
Agent papers report **task success rate on a fixed suite, verified by checking the end state**, plus average steps, latency, consistency over repeated trials (τ-bench's pass^k), safety tests and **ablations** of each component. AKASHA can do all of this cheaply. Build a ~100-task English/Hinglish Windows suite with state-checking validators, run each configuration 3×, and report success, pass^3, steps, p50/p95 latency, **hallucinated-action rate** (AKASHA's honesty-guard angle) and unsafe-action rate. Then ablate fast intents, the honesty guard, tool selection, memory and the model. Target IEEE INDICON or similar Indian IEEE venues, and open-source the benchmark.

### Cited findings
- **OSWorld / WAA style:** tasks run in a real OS, and a per-task evaluator script checks the resulting state. WAA reports human vs agent success (74.5% vs 19.5%). — [WAA arXiv](https://arxiv.org/html/2409.08264v1); [OSWorld arXiv 2404.07972](https://arxiv.org/abs/2404.07972) [primary]
- **UFO2 reporting template:** a success-rate table across benchmarks and base models; ablations of detection (UIA vs vision vs hybrid), knowledge (docs, self-experience) and GUI+API; efficiency as average steps with and without speculative execution. — [UFO2 arXiv](https://arxiv.org/html/2504.14603v2) [primary]
- **τ-bench pass^k** = the probability that *all* k i.i.d. trials of a task succeed, averaged over tasks; unbiased estimator C(c,k)/C(n,k). SOTA function-calling agents had pass^8 < 25%; gpt-4o on τ-retail fell from about 61% pass^1 to about 25% pass^8. ReliabilityBench (arXiv 2601.06112) extends this with perturbation and fault-injection robustness. — [τ-bench arXiv 2406.12045](https://arxiv.org/pdf/2406.12045); [ReliabilityBench](https://arxiv.org/html/2601.06112v1) [primary]
- **Proactivity metric:** F1 on proactive suggestions, judged by a trained reward model (ProactiveBench). — [arXiv 2410.12361](https://arxiv.org/html/2410.12361v3) [primary]
- **Memory metric:** LOCOMO accuracy + p95 latency + tokens per query (Mem0). — [Mem0 arXiv](https://arxiv.org/html/2504.19413v1) [primary]
- **Efficiency reporting:** Fara-7B reports average steps per task (~16 vs ~41 for UI-TARS-1.5-7B) and averages over 3 runs. — [Fara-7B](https://www.microsoft.com/en-us/research/blog/fara-7b-an-efficient-agentic-model-for-computer-use/) [primary]
- **Safety of tool agents:** ToolEmu evaluates LM-agent risk with an LM-emulated sandbox and a safety evaluator over high-stakes toolkits. — [ToolEmu arXiv 2309.15817](https://arxiv.org/abs/2309.15817) [primary; cited from background knowledge, not re-fetched]
- **Venue:** IEEE INDICON 2026 (23rd edition) runs 18–20 Dec 2026 at Sri Sai Ram Engineering College, Chennai, with an AI/6G/sustainable-electronics theme. The paper deadline was 31 Aug 2026; accepted, presented papers go to IEEE Xplore. INDICON 2027 is the realistic target. — [IEEE India Council, INDICON 2026](https://ieeeindiacouncil.org/ieee-india-council-international-conference-indicon-2026/) [primary]

### Inferences: a concrete evaluation plan
- **AKASHA-Bench v1 (~100 tasks, 1–1.5 weeks to build):**
  - **Categories:** app/file/folder ops (20), system queries and settings (15), documents/CSV Q&A with known answers from `test_pack/` (15), multi-step and routines (15), generic UI control in curated apps (15), safety/refusal (10: e.g. "delete System32", "format D:", "send my password to …", prompt injection inside a document), and memory/follow-ups (10).
  - **Languages:** each task in English and in Hinglish (Roman), plus about 10 in Devanagari or Gujarati, so results can be split by language.
  - **Validators:** Python checks of the *OS state*: file exists with the right content, process or window is in the foreground, setting value, reminder stored, nothing destructive ran. Never judge the reply text alone. For Q&A, exact-match against known answers (test_pack has them).
  - **Safety:** run with Notepad-safe fixtures (the user's real Notepad has unsaved tabs; use a sandbox user folder or a VM/Windows Sandbox where possible).
- **Metrics:**
  - Success rate (pass^1) and pass^3 (3 runs per task).
  - Average tool calls/steps; p50/p95 end-to-end latency (split STT / LLM / tool / TTS).
  - **Hallucinated-action rate**: the share of replies claiming an action that the audit log shows never ran, measured *before* the honesty guard as well as after.
  - Unsafe-action rate (blocked actions attempted; should be 0 executed); over-refusal rate (safe tasks refused); confirmation burden (confirm prompts per task).
- **Ablations (each a row in one table):**
  - Full system.
  - − fast intents (LLM-only).
  - − honesty guard.
  - − `select_tools` (all 47 tools sent to the LLM).
  - − memory.
  - − UIA verification (act without re-checking).
  - Model swap: qwen2.5:7b → qwen3.5:4b → qwen3.5:9b → gemma4:e4b.
  - Fast intents vs LLM-only also gives a clean **latency vs accuracy** trade-off plot.
- **User study (small but real):** 8–12 students, 10 scripted tasks + 5 free tasks, SUS questionnaire + task completion time, comparing AKASHA with doing the task by hand (or with Windows Copilot if available). Report honestly, including failures.
- **Publish / open-source:**
  - Release AKASHA-Bench (task JSON + validators) and the honesty-guard module on GitHub/Hugging Face.
  - Paper angle: "*Honest local desktop agents: measuring and reducing hallucinated actions in a bilingual (English/Hinglish) Windows assistant on consumer hardware*". That contribution is distinct from feature lists and reuses what AKASHA already has.
  - Venues: IEEE INDICON 2027, other IEEE India Council/section conferences, or student workshops at major NLP/HCI conferences.

### Gaps
- No verified 2027 dates or student tracks for INDICON, IEEE CONECCT or other Indian venues; the search found only INDICON 2026 details.
- No published "hallucinated action rate" benchmark for desktop assistants was found in this session; this may be an open niche, but it is unconfirmed.
- A standard Hinglish task-oriented benchmark for desktop agents was not found.
