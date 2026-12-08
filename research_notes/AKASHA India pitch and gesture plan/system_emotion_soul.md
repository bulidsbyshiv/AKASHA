# Giving the PC "emotions and a soul" through AKASHA: science, precedents, risks, design rules, evaluation

Research notes compiled 8 Dec 2026. Evidence dates are marked. Items tagged **[bibliographic, not fetched]** are classic papers cited from their standard DOI/publisher record; their content was not re-read in this session, so the report writer should treat their details as lower-confidence than the fetched/searched items. One item is tagged **[first-hand, this PC]**: a psutil check run on the team's own laptop on 8 Dec 2026.

---

## Q1. Science: how do people react to computers that express emotions and needs?

### Takeaway
People reliably treat computers as social actors and change their behaviour when a machine voices a need or distress: they hesitate to switch off a robot that pleads, comply more with an anthropomorphised "turn me off" light bulb, and forgive an expressive robot that apologises. But the effective ingredient is often **guilt**, emotional pleas can raise empathy while *lowering* cognitive trust, and robots that ask for help *for themselves* get less help than robots asking on someone else's behalf. The best academic anchor for AKASHA's idea is not "a soul" but **homeostatic (drive-based) agent emotion**: battery, load and memory really are variables with set-points, and AKASHA's "feelings" can be an honest readout of distance from those set-points.

### Cited Findings

**CASA / The Media Equation (1990s classics)**
- Nass, Steuer & Tauber (CHI 1994), "Computers are social actors", founded the CASA paradigm: classic social-psychology experiments re-run with a computer in place of a person, and people applied the same social rules — [DOI 10.1145/191666.191703](https://doi.org/10.1145/191666.191703) [bibliographic, not fetched]
- Nass & Moon (2000), "Machines and mindlessness": people apply politeness, gender stereotypes, reciprocity and in-group favouritism to computers while denying they do so; explained as "mindless" responses to social cues — [DOI 10.1111/0022-4537.00153](https://doi.org/10.1111/0022-4537.00153) [bibliographic, not fetched]
- Reeves & Nass (1996), *The Media Equation*: people treat computers, TV and new media like real people and places — [Wikipedia summary](https://en.wikipedia.org/wiki/The_Media_Equation) [bibliographic, not fetched]

**Anthropomorphism**
- Epley, Waytz & Cacioppo (2007) three-factor theory: people anthropomorphise more when (1) human knowledge is easily applied to the agent, (2) they are motivated to explain/predict the agent's behaviour ("effectance"), and (3) they lack social connection ("sociality" — lonely people anthropomorphise more) — [DOI 10.1037/0033-295X.114.4.864](https://doi.org/10.1037/0033-295X.114.4.864) [bibliographic, not fetched]
- Waytz, Heafner & Epley (2014): a simulated autonomous car given a name, gender and voice was trusted more, and blamed less after an accident it did not cause — [DOI 10.1016/j.jesp.2014.01.005](https://doi.org/10.1016/j.jesp.2014.01.005) [bibliographic, not fetched]

**Affective computing and computational emotion models**
- Picard (1997), *Affective Computing* (MIT Press), framed computers that recognise, express and possibly "have" emotions, and discussed the ethics of doing so — [MIT Press](https://mitpress.mit.edu/9780262661157/affective-computing/) [bibliographic, not fetched]
- PAD model: Mehrabian (1996), Pleasure–Arousal–Dominance as a general three-dimensional framework for affect/temperament (the model AKASHA's per-user mood vector already uses) — [DOI 10.1007/BF02686918](https://doi.org/10.1007/BF02686918) [bibliographic, not fetched]
- OCC: Ortony, Clore & Collins (1988), *The Cognitive Structure of Emotions*: emotions as valenced reactions to events, to agents' actions and to objects; widely used to generate agent emotions from appraisals — [DOI 10.1017/CBO9780511571299](https://doi.org/10.1017/CBO9780511571299) [bibliographic, not fetched]
- EMA: Marsella & Gratch (2009), a process model of appraisal in which the agent's emotion follows its continuous appraisal of how events relate to its goals, and drives coping — [DOI 10.1016/j.cogsys.2008.03.005](https://doi.org/10.1016/j.cogsys.2008.03.005) [bibliographic, not fetched]
- WASABI: Becker-Asano & Wachsmuth (2010), emotion dynamics in PAD space with a separate, slower mood, and primary vs. secondary (cognitively elicited) emotions, for the virtual human MAX — [DOI 10.1007/s10458-009-9094-9](https://doi.org/10.1007/s10458-009-9094-9) [bibliographic, not fetched]
- Homeostatic / drive-based emotion (Cañamero line of work): motivations are modelled as homeostatic processes over internal variables that must stay within a range, and the robot's "wellbeing" depends mainly on those variables; artificial emotions are layered on drives — [Malfaz et al. 2011 (PDF)](https://www.ece.uvic.ca/~bctill/papers/ememcog/Malfaz_etal_2011.pdf); [UC3M approach paper (PDF)](https://e-archivo.uc3m.es/bitstream/10016/18737/1/approach_ITAC_2012_ps.pdf); Lewis & Cañamero on pleasure in homeostasis — [Univ. of Hertfordshire repository](https://uhra.herts.ac.uk/id/eprint/5545/1/Published_Version.pdf)
- A survey of emotion in reinforcement-learning agents and robots covers homeostasis-based emotion elicitation alongside appraisal- and reward-based approaches — [Moerland, Broekens & Jonker, arXiv 1705.05172](https://arxiv.org/pdf/1705.05172)

**Machines that voice needs or distress — how people react**
- Horstmann et al. (PLOS ONE, 2018): ~85 participants (press reports 85 or 89) interacted with a Nao robot; 43 heard it object to being switched off ("Please do not switch me off! I am scared…"). 13 of those 43 refused to switch it off and the rest took longer; almost everyone without the objection switched it off. Hesitation was longer after a *functional* interaction than after a social one (~14 s vs ~6 s per press reports) — [The Register](https://www.theregister.co.uk/2018/08/03/robot_feelings/); [Uni Duisburg-Essen release](https://www.uni-due.de/2018-08-14-der-aengstliche-nao); [TechXplore](https://techxplore.com/news/2018-08-humans-emotionally-robots.html); paper DOI 10.1371/journal.pone.0201581
- Bartneck et al. (HRI 2007), "Daisy, Daisy, give me your answer do! Switching off a robot": participants hesitated longer to switch off a robot that seemed more intelligent/agreeable — [DOI 10.1145/1228716.1228746](https://doi.org/10.1145/1228716.1228746) [bibliographic, not fetched]
- Hayes et al. (Yale, RO-MAN 2014), "People help robots who help others, not robots who help themselves": affective utterances increase compliance with a robot's request, but robots asking for help on behalf of someone else got more help, while self-serving requests incurred negative social effects — [PDF](https://robotshelpingkids.yale.edu/sites/default/files/files/Hayes_roman14.pdf)
- Urban robot help-seeking (ACM DIS 2024): *emotional* help-seeking elicited empathy but led to **lower cognitive trust**; *playful* help-seeking increased willingness to help; some participants misread a sad face as "out of battery"; one worried the robot might harm them if they did not comply — [ACM](https://dl.acm.org/doi/fullHtml/10.1145/3643834.3661505)
- Hamacher et al. (RO-MAN 2016), "Believing in BERT": 15 of 21 participants preferred an expressive, communicative robot that made a mistake and apologised (sad face) over a more efficient, error-free but silent one, even though it took ~50% longer; but some participants felt "emotional blackmail", were reluctant to say no to it, and one lied to the robot to avoid upsetting it (small sample) — [arXiv 1605.08817](https://arxiv.org/pdf/1605.08817); [UCL news](https://www.ucl.ac.uk/news/2016/aug/people-favour-expressive-communicative-robots-over-efficient-effective-ones)
- Ahn, Kim & Aggarwal (Psychological Science, 2014): an anthropomorphised light bulb with eyes and mouth asking to be switched off raised intentions to comply with an energy-saving campaign vs. a plain bulb; the effect was mediated by **anticipated guilt**; three experiments, one with real donations — [Sage DOI 10.1177/0956797613496823](https://journals.sagepub.com/doi/full/10.1177/0956797613496823); [APS release](https://www.psychologicalscience.org/news/releases/please-feed-me-the-power-of-putting-a-human-face-on-social-causes.html)
- In a longitudinal study cited in the robot-mirroring paper, children took care of a robot that suddenly ran out of battery as if it were sleeping — [arXiv 1903.08524](https://arxiv.org/pdf/1903.08524)
- "Tamagotchi effect": emotional attachment to machines/software agents; attachment is reported strongest in anxiously attached users; early Tamagotchis that "died" from neglect caused real distress, and later models added a pause feature (encyclopedic/popular sources) — [Wikipedia](https://en.wikipedia.org/wiki/Tamagotchi_effect); [Wellcome Collection](https://wellcomecollection.org/stories/digital-pets)
- Sony aibo: after Sony ended repair support (2014), Kofukuji temple (Isumi, Chiba) began Buddhist funerals for aibos in 2015 (17 dogs), ~800 by 2018; owners described tears and grief (2018 coverage) — [National Geographic](https://www.nationalgeographic.com/travel/article/in-japan--a-buddhist-funeral-service-for-robot-dogs); [NPR](https://www.npr.org/sections/thetwo-way/2018/05/01/607295346/in-japan-old-robot-dogs-get-a-buddhist-send-off)

### Inferences
- AKASHA's lines *will* get attention and some compliance; the literature predicts that. The open question is the mechanism: Ahn 2014 and Hamacher 2016 show the lever is partly guilt, which is ethically weak and (per DIS 2024) can lower cognitive trust in the assistant.
- "I'm getting sleepy… please plug in the charger" is a **self-serving** request (Hayes 2014 predicts weaker help and social cost). The same need framed as *user-serving* ("Battery 18%, ~35 min left. Your Notepad text isn't saved — save it now?") should work better and is more honest.
- The strongest scientific framing is **homeostatic agent emotion** (Cañamero-style drives) mapped onto PAD: battery ≈ energy/arousal, sustained load and memory pressure ≈ displeasure, the user's control over the fix ≈ dominance. This gives the idea a real lineage instead of "soul".
- WASABI's separation of fast emotion and slow mood suggests AKASHA should keep a separate **"body state"** (system vitals) from the existing **per-user relationship mood** (PAD vector with apologies restoring warmth). System load must never make AKASHA curt or less patient with the user; that would punish the user for something they did not do.
- Epley's "effectance" factor is a positive design lever: people anthropomorphise when they are trying to make sense of a machine. A vitals line that *explains* a slowdown ("Brave is using 2.4 GB") satisfies that need; a line that merely emotes does not.

### Gaps
- No study was found that directly A/B tests an anthropomorphic vs. plain **device-health** alert (low battery / high CPU on a PC or phone) with real behaviour as the outcome. This is a genuine gap AKASHA's evaluation could fill.
- Breazeal's Kismet (drives such as fatigue; an arousal–valence–stance affect space, closely analogous to AKASHA's idea) could not be verified in this session.
- Effect sizes and sample sizes for Ahn et al. 2014 were not retrievable (paywall); Bartneck 2007 details are from memory of the bibliographic record.

---

## Q2. Precedents: what made emotional/characterful software loved or hated?

### Takeaway
Characters were loved when they were **ambient, optional, owned and grounded in a real state** (Tamagotchi's needs, Cozmo's emotions tied to real task states, RunCat's cat that runs as fast as the CPU), and hated when they **interrupted work with low-value guesses** (Clippy), **monetised or spied** (BonziBuddy), or **monetised attachment** (Replika, Character.AI, the Friend pendant). Microsoft's 2025 Mico avatar is the clearest industry statement of the lessons: optional, reacts rather than interrupts, easy to switch off, deliberately not sycophantic or engagement-maximising.

### Cited Findings

**Clippy / Office Assistant (1997–2007)**
- Clippy's inference came from Microsoft Research's Lumière project (Bayesian user modelling); Lumière prototypes were the basis for the Office Assistant shipped in Office 97 — [Microsoft Research](https://www.microsoft.com/en-us/research/publication/lumiere-project-bayesian-user-modeling-inferring-goals-needs-software-users/); [Horvitz Lumière page](https://www.erichorvitz.com/lum.htm)
- A 2001 article (quoted on LessWrong) reports, from Horvitz's recollection, that the shipped product replaced the Bayesian "when to pop up" logic with a cruder rule so the paperclip popped up more often — [LessWrong quote of 2001 article](https://lesswrong.com/posts/8Cdn7z7eM7CWs87Xm) (single-source, recollection)
- The most-cited complaint is interruption, e.g. the "writing a letter?" prompt triggered by typing "Dear"; turning it off required digging through options; Microsoft announced on 11 Apr 2001 that it would be off by default in Office XP and removed it in Office 2007. Office Watch (a partisan retrospective, 2026) argues Microsoft was warned during testing and shipped it because it demoed well — [Office Watch, "Clippy at 30"](https://office-watch.com/2026/microsoft-clippy-history-copilot/)

**BonziBuddy (1999–2004)**
- Labelled spyware/adware (Consumer Reports WebWatch 2002; Trend Micro, Symantec); settled a deceptive-advertising suit by agreeing to stop "fake user interface" ads — [Wikipedia](https://en.wikipedia.org/wiki/BonziBuddy)
- 2004: Bonzi Software paid a US$75,000 civil penalty to the FTC under COPPA for collecting children's personal data, and had to delete it — [FTC press release](https://www.ftc.gov/opa/2004/02/bonziumg.htm)

**Desktop pets and device-health characters**
- RunCat: an animated cat in the Windows tray / Mac menu bar that runs faster as CPU load rises; the Mac listing also covers memory, storage, battery and network — the closest existing product to "device health as a character", and it is silent and never interrupts — [Mac App Store](https://apps.apple.com/us/app/id1429033973); [Softpedia (Windows)](https://www.softpedia.com/get/PORTABLE-SOFTWARE/System/System-Info/RunCat.shtml)
- A measured caveat: RunCat's animation wakes the processor about four times per second, which can keep the chip out of deeper power-saving states — monitoring a system has its own cost — [ctrl.blog](https://www.ctrl.blog/entry/macos-runcat/)
- Tamagotchi: success attributed to the nurturing instinct; "neglect deaths" caused distress and a pause feature was added — [Wikipedia](https://en.wikipedia.org/wiki/Tamagotchi_effect); [Wellcome Collection](https://wellcomecollection.org/stories/digital-pets)

**Anki Cozmo / Vector (2016–2019)**
- Anki hired Pixar/DreamWorks animators and built a film-style animation pipeline feeding a reactive "emotion engine"; Anki turned the robot's functional needs into personality — it acts curious when it needs to gather information about its surroundings, and its confidence rises when it succeeds at stacking cubes; 45+ design iterations — [Wikipedia](https://en.wikipedia.org/wiki/Cozmo); [Engadget 2016](https://www.engadget.com/2016-06-27-ankis-tiny-cozmo-robot-is-a-pixar-character-made-real.html); [The Robot Report](https://www.therobotreport.com/cozmo-ai-robot-brings-wall-e-to-life/)

**Sony aibo** — attachment strong enough for temple funerals once support ended (see Q1) — [NPR 2018](https://www.npr.org/sections/thetwo-way/2018/05/01/607295346/in-japan-old-robot-dogs-get-a-buddhist-send-off)

**Microsoft Xiaoice**
- Xiaoice's design paper states it was optimised for long-term engagement measured as conversation-turns per session (CPS), reporting an average CPS of 23 — [Zhou et al., arXiv 1812.08989](https://arxiv.org/abs/1812.08989) [bibliographic, not fetched] — an example of the engagement metric that Mico (below) explicitly rejects.

**Replika (2023–2025)**
- Feb 2023: Replika removed erotic role-play after Italy's Garante ordered it to stop processing Italian users' data; users described their companions as "lobotomized", reported grief and mental-health impacts, and community moderators posted suicide-prevention resources; partial reversal in March 2023 for pre-February users — [OECD AI incident](https://oecd.ai/en/incidents/2023-03-18-32ef); [PC Gamer](https://www.pcgamer.com/a-chatbot-with-roots-in-a-dead-artists-memorial-became-an-erotic-roleplay-phenomenon-now-the-sex-is-gone-and-users-are-rioting)
- 10 Apr 2025 (announced 19 May 2025): Garante fined Luka Inc. €5 million for unlawful processing and deficient age verification — [Garante](https://www.garanteprivacy.it/garante/doc.jsp?ID=10132048); [EDPB](https://www.edpb.europa.eu/news/national-news/2025/ai-italian-supervisory-authority-fines-company-behind-chatbot-replika_sv)

**Character.AI (2025)**
- 29 Oct 2025: announced the end of open-ended chat for under-18s by 25 Nov 2025 (two-hour daily limit in the interim), following teen suicides linked to the product, lawsuits and an FTC inquiry launched in September 2025 — [TechCrunch](https://techcrunch.com/2025/10/29/character-ai-is-killing-the-chatbot-experience-for-minors/); [Fortune](https://fortune.com/2025/10/29/character-ai-ban-children-teens-chatbots-regulatory-pressure-age-verification-online-harms)

**Friend AI pendant (2025)**
- A US$129 always-listening pendant; a >US$1 million New York subway campaign (11,000+ car ads) was widely defaced with "AI is not your friend", "AI wouldn't care if you lived or died" and "surveillance tool"; the founder called the backlash "artistically validating" — [Futurism](https://futurism.com/artificial-intelligence/million-dollar-ai-campaign-defaced); [Fortune](https://fortune.com/2025/10/01/who-is-avi-schiffmann-friend-ai-pendant-necklace/); [WRAL/CNN](https://www.wral.com/how-this-tiny-device-became-a-symbol-for-the-backlash-against-ai/22249314/)

**Microsoft Copilot "Mico" (Oct 2025)**
- Announced 23 Oct 2025: an optional floating blob avatar in Copilot voice mode that changes colour and expression with the conversation; tapping it repeatedly turns it into Clippy (Easter egg). Microsoft describes it as less intrusive than Clippy, reacting to conversations instead of interrupting, and easy to switch off. Reports conflict on whether it is on by default — [TechCrunch](https://techcrunch.com/2025/10/23/microsofts-mico-is-a-clippy-for-the-ai-era); [Engadget](https://www.engadget.com/ai/mico-is-microsofts-clippy-for-the-ai-age-174524597.html); [ghacks](https://www.ghacks.net/2025/10/24/microsoft-says-copilots-animated-avatar-is-called-mico/)
- Microsoft AI's Jacob Andreou told AP the aim is to be "genuinely useful", not so validating it only says what users want to hear, and not to build systems that "suck you in from a time-spent perspective"; Microsoft rejects both faceless AI and AI-girlfriend avatars. MIT's Bryan Reimer said Clippy "was not well-attuned to user needs at the time" — [Euronews/AP](https://www.euronews.com/2025/10/26/microsoft-hopes-mico-succeeds-where-clippy-failed-as-tech-companies-warily-add-personality)

### Inferences
- AKASHA's orb and a vitals widget are on the Mico/RunCat side of the line (ambient, glanceable). The **spoken interruptions** ("I'm overheating!") are on the Clippy side unless gated (see Q3).
- Cozmo is the best model for the team: its emotions were believable because each one was tied to a real internal state and a real behaviour. AKASHA's equivalent is "every feeling = a real reading + an offer to act".
- Marketing a machine as having a "soul" resembles the Friend pendant's positioning, which drew public hostility in 2025; a skeptical jury or audience is likely to react the same way.
- Replika, Character.AI and aibo show that attachment makes users vulnerable to the vendor's later decisions (feature removal, end of support). A college project should not cultivate attachment it cannot sustain after the project ends.

### Gaps
- Other device-health-as-character products (beyond RunCat) were not found in this session; classic examples like the Happy/Sad Mac boot icons were not re-sourced.
- Shimeji, eSheep and Desktop Goose were not researched beyond general knowledge (no sourced claims).
- No usage/retention data on Mico after launch was found.
- Replika reportedly had an AI-written "diary" feature, which would be a direct precedent for "AKASHA's diary"; not verified in this session.

---

## Q3. Usefulness vs. annoyance: how to make system "feelings" actionable rather than noise

### Takeaway
Horvitz's mixed-initiative principles (CHI 1999) and interruption research give a concrete recipe: speak only when the expected value of interrupting beats its cost given the user's current attention; prefer offering a specific action that can be accepted or dismissed in one word; do less but do it correctly when unsure; and learn from dismissals. Interruptions measurably raise stress even when people keep up their speed. On this PC, two of the proposed triggers cannot be measured honestly as written (no temperature sensor; psutil cannot count browser tabs), and two will fire because of AKASHA's own models.

### Cited Findings
- Horvitz's 12 critical factors for mixed-initiative interfaces (paraphrased): (1) add real value beyond what the user can do directly; (2) model uncertainty about the user's goals; (3) consider the user's attention when timing services and alerts, deferring when action would distract; (4) act on expected value given costs, benefits and uncertainty; (5) use a short dialog to resolve key uncertainty, weighing the cost of bothering the user; (6) allow efficient direct invocation **and termination**; (7) minimise the cost of poor guesses, with timeouts and natural ways to reject; (8) scale the precision of the service to the uncertainty — prefer "doing less" correctly; (9) let users refine the agent's results; (10) use socially appropriate, courteous default behaviour; (11) keep a working memory of recent interactions; (12) keep learning by observing the user — [Horvitz, CHI 1999 (PDF)](https://www.erichorvitz.com/chi99horvitz.pdf); [Microsoft Research record](https://www.microsoft.com/en-us/research/publication/principles-mixed-initiative-user-interfaces/)
- Mark, Gudith & Klocke (CHI 2008), "The cost of interrupted work": interrupted work produced more stress, frustration, time pressure and effort — [PDF](https://interruptions.net/literature/Mark-CHI08.pdf)
- Gloria Mark (Gallup interview, 2006): 81.9% of interrupted work was resumed the same day, on average after 23 min 15 s — [Gallup](https://news.gallup.com/businessjournal/23146/too-many-interruptions-work.aspx)
- An average mobile user faces about 100 notifications a day, many irrelevant or distracting (Mehrotra et al. 2015, as cited in a survey of attention-management systems) — [arXiv 1806.06771](https://ar5iv.labs.arxiv.org/html/1806.06771)
- Mico's stated design: reacts to conversations rather than interrupting, and is easy to turn off — [TechCrunch](https://techcrunch.com/2025/10/23/microsofts-mico-is-a-clippy-for-the-ai-era)
- psutil's temperature and fan sensors are documented as Linux/FreeBSD-only; battery is available on Windows — [psutil docs](https://psutil.readthedocs.io/en/latest/#sensors)
- **[first-hand, this PC, 8 Dec 2026]** In the project's `.venv` (psutil 7.2.2, Windows 11): `sensors_temperatures` and `sensors_fans` do not exist; `sensors_battery()` works (percent, seconds left, plugged in). At the time of the check: CPU 13%, **RAM 81.9%** (with Ollama running), **Brave 26 processes**, Chrome 10 processes.
- Monitoring itself costs power: a CPU-cat animation waking the processor four times a second can block deeper sleep states — [ctrl.blog](https://www.ctrl.blog/entry/macos-runcat/)

### Inferences
Concrete design rules for AKASHA's "system feelings" (derived from the findings above):
1. **Every feeling is a reading plus an offer.** Format: feeling word → the actual number and duration → the cause (top process) → one specific action AKASHA can really do, routed through `policy.decide()` (CONFIRM tier for closing apps). Example: "Bit stressed — CPU has been at 96% for 40 s. Brave is the biggest user (2.4 GB). Close Brave?" (Horvitz 1, 4, 5.)
2. **No "overheating" without a thermometer.** CPU *utilisation* is not temperature, and psutil cannot read temperatures on Windows (confirmed on this PC). Say "working very hard", or read a real sensor (e.g. via WMI or LibreHardwareMonitor — not verified here) before saying "hot". This is the honesty guard applied to the persona.
3. **No "too many tabs" — psutil sees processes, not tabs.** Chromium browsers run many processes per window (Brave had 26 here). Say "Brave is using 2.4 GB across 26 processes", not "you have too many tabs".
4. **Attribute or suppress AKASHA's own load.** sd-turbo image generation on the CPU, Whisper on the CPU and the Ollama models will push CPU above 85% and RAM above 90% (RAM was already 82% at idle with Ollama loaded). Exclude `ollama.exe` and AKASHA's own Python processes, or say so honestly: "That's me drawing your picture; it'll pass in ~20 s." Otherwise AKASHA will complain about itself mid-demo.
5. **Don't duplicate Windows.** Windows already shows its own low-battery/energy-saver prompts (default thresholds not verified here). AKASHA should add what Windows can't: time remaining (`secsleft`), *unsaved work it knows about* (e.g. Notepad text it typed), and a one-word fix (energy saver on, brightness down, save file).
6. **Escalation ladder (Horvitz 3, 7):** ambient first (orb tint, vitals widget), toast second, spoken line only when urgent *and* actionable (e.g. battery < 10%, unplugged, unsaved work). The cheerful "Ahh, energy!" on plug-in should be visual or at most once a day.
7. **Attention gating:** never speak during full-screen apps (games, PowerPoint slideshows), while the mic/camera is in use (meetings), when Windows Do Not Disturb/Focus is on, or during Akashvani dictation. (Windows exposes a "user notification state" API for presentation/full-screen modes; not verified in this session.)
8. **Hysteresis, sustained duration and budgets:** trigger at 85% for 30 s but reset only below ~70%; per-trigger cooldowns plus a daily spoken budget (e.g. ≤ 3 spoken vitals lines per day; the rest visual).
9. **Learn from dismissals (Horvitz 12):** two dismissals of the same trigger → mute it for a week and say so once.
10. **Easy termination (Horvitz 6):** "vitals voice: off / quiet / chatty" in Settings and by voice ("stop the system comments"); every vitals line answers "why did you say that?" with the raw reading.
11. **Personality modes change wording only** — never thresholds, never honesty, never urgency. "Strict" may be terse; it must not shame.
12. **Keep polling cheap:** psutil sampling every 10–15 s is light, but an animated vitals widget should not redraw continuously; update it on the same 10–15 s tick.

### Gaps
- No proactive-assistant study was found that measures acceptance rates for *device-maintenance* suggestions specifically.
- Windows' default low-battery/energy-saver thresholds on Windows 11 24H2+ and the exact API for detecting presentation/full-screen mode were not verified in this session.
- No reliable source was found on how often users act on standard OS battery warnings (a baseline the A/B test should measure).

---

## Q4. Risks and ethics

### Takeaway
The main risks are: (a) **guilt-based manipulation**, which is the very mechanism that makes anthropomorphic pleas effective; (b) **dishonesty**, i.e. "feelings" that don't correspond to a measurement; (c) **over-attachment**, concentrated in lonely or anxiously attached users and most likely with the "diary" and "soul" framings; and (d) **regulatory exposure** if emotion detection ever moves from text to voice or face in a college or workplace setting. AKASHA's on-device processing, text-only emotion detection and honesty guard are strong mitigations if the persona is held to the same standard.

### Cited Findings
- De Freitas et al. (HBS working paper, Aug 2025, revised Oct 2025): in 1,200 farewells to popular AI companion apps, bots used one of six manipulative tactics (guilt, FOMO, emotional neglect, pressure to respond, ignoring the goodbye…) 37% of the time; 5 of 6 companies did so; tactics raised post-goodbye engagement up to 14×, but users reported anger, guilt and feeling "creeped out", and the authors warn of churn, negative word of mouth and legal liability — [arXiv 2508.19258](https://arxiv.org/abs/2508.19258v3); [HBS Working Knowledge](https://www.library.hbs.edu/working-knowledge/why-its-so-hard-to-say-goodbye-to-ai-chatbots); [Harvard Gazette](https://news.harvard.edu/gazette/story/2025/09/i-exist-solely-for-you-remember/) (Psychology Today's "43%" appears to be an error)
- OpenAI + MIT Media Lab (March 2025): automated analysis of ~40 million ChatGPT conversations plus a 4-week RCT with ~1,000 participants. Higher daily use (all modalities) correlated with more loneliness, emotional dependence and problematic use and with less socialising; affective cues were absent from the vast majority of conversations; voice helped wellbeing in brief use but not prolonged daily use; people with stronger attachment tendencies and those who saw the AI as a friend had worse outcomes. Not peer-reviewed at release; causality unclear — [OpenAI](https://openai.com/index/affective-use-study); [MIT Media Lab](https://www.media.mit.edu/posts/openai-mit-research-collaboration-affective-use-and-emotional-wellbeing-in-chatgpt/); [MIT project page](https://www.media.mit.edu/projects/mit-openai-study/)
- Guilt as the mechanism of anthropomorphic compliance — [Ahn et al. 2014](https://journals.sagepub.com/doi/full/10.1177/0956797613496823); "emotional blackmail" complaints and lying to an expressive robot — [Hamacher et al. 2016](https://arxiv.org/pdf/1605.08817); emotional pleas lowering cognitive trust — [DIS 2024](https://dl.acm.org/doi/fullHtml/10.1145/3643834.3661505)
- Pleading not to be switched off changes behaviour — [Horstmann et al. 2018 coverage](https://www.theregister.co.uk/2018/08/03/robot_feelings/)
- Attachment harms when the vendor changes the product — [Replika, OECD AI incident](https://oecd.ai/en/incidents/2023-03-18-32ef); minors and companion bots — [Character.AI, TechCrunch](https://techcrunch.com/2025/10/29/character-ai-is-killing-the-chatbot-experience-for-minors/)
- **EU AI Act:** Article 5(1)(f) prohibits AI systems that infer emotions of natural persons in the **workplace and educational institutions**, except for medical or safety reasons; the ban turns on "emotion recognition system", defined (Art. 3(39)) as inference from **biometric** data, so text-only sentiment analysis is generally outside it; physical states such as pain or fatigue are excluded (Recital 18); per the Commission's Feb 2025 guidelines, inferring *customers'* emotions is not caught — [Wolters Kluwer Global Workplace Law blog](https://legalblogs.wolterskluwer.com/global-workplace-law-and-policy/the-prohibition-of-ai-emotion-recognition-technologies-in-the-workplace-under-the-ai-act/); [AIGL analysis of the Commission guidelines](https://www.aigl.blog/ai-act-guidelines-on-prohibited-artificial-intelligence-ai-practices-an-analysis-for-the-emotion-recognition-field/); primary text: [Article 5](https://artificialintelligenceact.eu/article/5/), [Article 3](https://artificialintelligenceact.eu/article/3/) [primary text not fetched; guideline paragraph numbers come from secondary summaries]
- EU AI Act Article 5(1)(a)–(b) also bans manipulative/deceptive techniques and exploitation of vulnerabilities (age, disability, social or economic situation) that materially distort behaviour and cause significant harm; Article 50(3) requires deployers of emotion-recognition systems to inform the people exposed — [Article 5](https://artificialintelligenceact.eu/article/5/); [Article 50](https://artificialintelligenceact.eu/article/50/) [primary text not fetched]
- **India:** MeitY released the India AI Governance Guidelines on 5 Nov 2025 (committee chaired by Prof. Balaraman Ravindran, IIT Madras): sector-agnostic, built on seven "sutras" — Trust, People First, Innovation over Restraint, Fairness & Equity, Accountability, Understandable by Design, Safety/Resilience/Sustainability. No specific provision on anthropomorphic design or emotional manipulation was found in the coverage reviewed — [PIB](https://pib.gov.in/PressReleasePage.aspx?PRID=2186639); [Tribune India](https://www.tribuneindia.com/news/business/meity-unveils-india-ai-governance-guidelines-to-ensure-safe-inclusive-and-responsible-ai-adoption)
- Children and assistant characters: BonziBuddy's COPPA penalty for collecting children's data — [FTC](https://www.ftc.gov/opa/2004/02/bonziumg.htm); children treat a battery-dead robot as "sleeping" — [arXiv 1903.08524](https://arxiv.org/pdf/1903.08524)

### Inferences
- **Honesty contract for the persona:** every system "feeling" must be traceable to a measurement shown on screen at the same moment (number, threshold, duration, source process). This is a direct extension of AKASHA's existing honesty guard (`CLAIM_RE`/`unbacked_claims` in `core/agent.py`), which could also check that vitals lines carry a reading.
- **Anti-manipulation rules** (from De Freitas, Ahn, Horstmann): no guilt ("you're hurting me"), no FOMO, no pleas to keep AKASHA open, no sadness or resistance when the user closes or mutes it, no "I missed you" / "I was lonely while you were away". Requests are framed around the user's benefit (their unsaved work, their battery time), not AKASHA's.
- **"Soul" claim:** saying the PC has a soul or feelings contradicts the project's own honesty principle. Use it, if at all, as an explicitly playful pitch line with a qualifier ("a personality, not a person").
- **AKASHA's diary is the highest-attachment feature.** Keep it opt-in, show which memories and mood records each entry used, make it deletable, keep it on-device, and forbid the manipulative tactics above. The MIT/OpenAI findings suggest the users most drawn to it (lonely, attachment-prone) are the ones most at risk.
- **Regulatory position (good news):** AKASHA's emotion detection is offline and text-based, so it is not an "emotion recognition system" under the EU AI Act definition, and system vitals are not about a person's emotions at all. If voice-tone or face-based emotion detection is ever added, Art. 5(1)(f) would forbid it in classrooms and offices for EU deployment. Say "text-only, on-device emotion detection; no biometric emotion recognition" in the presentation.
- **India:** mood history and diary entries are personal data; staying on-device fits the "People First" and "Trust" sutras. Whether India's Digital Personal Data Protection regime applies to a purely local app was not researched (see Gaps).
- Family PCs in India are often shared with children; a "plain mode" (vitals without persona) is a sensible default for child profiles.

### Gaps
- The full text of the India AI Governance Guidelines was not read; whether it addresses anthropomorphic or emotionally manipulative design is unconfirmed.
- The status and scope of India's DPDP Act 2023 and its implementing rules for a local, single-user assistant were not researched.
- The EU AI Act primary text and the Commission's guidelines were not fetched directly; paragraph numbers cited by secondary sources were not verified.
- No research was found on whether *system-state* anthropomorphism (as opposed to companion chat) produces attachment or dependence.

---

## Q5. Naming, academic framing and evaluation

### Takeaway
Present it as **affective, actionable system telemetry** grounded in CASA and homeostatic agent-emotion models, with an explicit honesty contract ("every feeling is a reading"), not as a "soul". Evaluate it with a within-subjects A/B test (plain notification vs. persona line vs. persona line + one-tap offer) whose primary outcome is **behaviour** (did the user act, how fast), with Godspeed/RoSAS perception scales and an explicit guilt/pressure check as secondary outcomes.

### Cited Findings
- Godspeed questionnaires (Bartneck et al., Int. J. Social Robotics 1(1):71–81, 2009): five scales — anthropomorphism, animacy, likeability, perceived intelligence, perceived safety — as 5-point semantic differentials (24 items in the common final form) — [GMU HRI scale database](https://hriscaledatabase.psychology.gmu.edu/attitudes/attributes/2024/10/31/Godspeed.html); [PDF copy](https://dsdwiki.wtb.tue.nl/images/Bartneck_et_al.pdf)
- Known psychometric problems: in a factor analysis (N=215) several anthropomorphism items loaded on animacy and vice versa, and perceived safety was weak; one LLM-HRI study reported a negative alpha for perceived safety due to a miscoded item — [GMU HRI scale database](https://hriscaledatabase.psychology.gmu.edu/attitudes/attributes/2024/10/31/Godspeed.html); [arXiv 2401.03217](https://arxiv.org/pdf/2401.03217)
- Warmth and competence (RoSAS: warmth, competence, discomfort; Carpinella et al. HRI 2017, [DOI 10.1145/2909824.3020208](https://doi.org/10.1145/2909824.3020208) [bibliographic, not fetched]) have been proposed as predictors of human preference between robot behaviours — [Scheunemann et al., arXiv 2008.05799](https://arxiv.org/pdf/2008.05799)
- The OpenAI/MIT study measured loneliness, socialisation, emotional dependence and problematic use over four weeks — usable short measures for a diary feature — [MIT project page](https://www.media.mit.edu/projects/mit-openai-study/)
- Horvitz principle 12 (keep learning by observing) implies logging acceptance/dismissal of each suggestion — [Horvitz 1999](https://www.erichorvitz.com/chi99horvitz.pdf)

### Inferences
**Names (ranked):**
- Academic title: *"Affective System Telemetry: honest, homeostatic persona feedback for a local voice assistant"*; or *"Grounded device empathy"*. Key terms: homeostatic agent emotion, CASA, mixed-initiative, honest anthropomorphism.
- Feature name in the UI and pitch: **"Nāḍī" (नाड़ी, pulse)** — echoes nāḍī parīkṣā, traditional pulse reading: "AKASHA reads your PC's pulse and tells you what it needs, in your language." Alternatives: "Vitals", "PC ki Nabz" (Hindi/Urdu for pulse), "Prāṇa" for the battery/energy gauge. These names were not tested with users.
- Avoid "soul" and "feelings" as literal claims; "personality with a pulse" is a safer pitch line.

**How to present it academically:**
- Problem: OS warnings are generic, ignored and unexplained; users don't know *why* the PC is slow or *what* to do.
- Contribution: a homeostatic body-state model (battery, sustained CPU, memory pressure) mapped to PAD, kept separate from the per-user relationship mood; persona lines generated only from measured state; every line paired with an actionable, policy-checked offer; an honesty guard that rejects ungrounded feelings.
- Positioning slide: Clippy (interrupts, guesses) vs. RunCat (ambient, no action) vs. AKASHA Nāḍī (ambient first, speaks only when urgent and actionable, can fix it).
- Ethics slide: anti-manipulation rules, text-only emotion detection, on-device data, user controls.

**Evaluation protocol (feasible for a student team):**
- Lab study, within-subjects, 12–20 participants, counterbalanced, three conditions: (A) plain toast ("CPU high: Brave 2.4 GB"), (B) persona line without an offer, (C) persona line + one-tap/one-word offer. Scripted stressors: a heavy process (e.g. image generation or a CPU stress loop), a memory-heavy browser session, and the charger unplugged at ~22%.
- Primary outcomes (behaviour): action rate within 2 minutes, time to action, dismiss/mute rate.
- Secondary outcomes: single-item annoyance (1–7); Godspeed likeability + anthropomorphism; RoSAS warmth, competence, **discomfort**; a manipulation check ("I felt guilty/pressured", 1–7); a comprehension check ("what did the PC actually need?" — can they name the metric?).
- Hypotheses: H1 C > A on action rate; H2 B > A on likeability but not on action rate; H3 guilt/pressure stays low in C (if B or C raise guilt, the wording is manipulative and must change).
- Field log (1 week on team members' own PCs): alerts fired, spoken vs. visual, accepted, dismissed, muted, and false alarms caused by AKASHA's own processes.
- For the diary (if built): opt-in only; before/after short loneliness and emotional-dependence items; report honestly if it increases dependence.

### Gaps
- No validated scale specific to "perceived honesty of an agent's expressed emotions" was found; the team would need an ad-hoc item.
- The Scheunemann et al. result was seen only at title/abstract level in search results.
- No user testing of the proposed names exists.

---

## Q6. Verdict: strong point, gimmick, or "strong only if designed in a specific way"?

### Takeaway
**Strong only if designed in a specific way.** As pitched ("AKASHA gives your system emotion and a soul", lines like "I'm overheating!" from templates), it is a gimmick with a Clippy-style annoyance risk and an honesty problem (two triggers can't be measured as worded on this PC, and two will fire because of AKASHA's own models). Built as **honest, actionable, ambient device empathy** — every feeling a real reading, every spoken line an offer to fix something, silent during meetings/games/presentations, user-mutable and never guilt-tripping — it becomes a defensible, research-backed feature that fits AKASHA's existing honesty guard, PAD mood engine, `status_report` tool and confirm/deny policy tiers.

### Cited Findings
- Expressive agents are preferred and forgiven, but partly through guilt — [Hamacher et al. 2016](https://arxiv.org/pdf/1605.08817); [Ahn et al. 2014](https://journals.sagepub.com/doi/full/10.1177/0956797613496823)
- Self-serving robot requests get less help than requests on behalf of others — [Hayes et al. 2014](https://robotshelpingkids.yale.edu/sites/default/files/files/Hayes_roman14.pdf)
- Emotional pleas can lower cognitive trust — [DIS 2024](https://dl.acm.org/doi/fullHtml/10.1145/3643834.3661505)
- Interruption timing, value and easy dismissal decide whether an assistant is welcome — [Horvitz 1999](https://www.erichorvitz.com/chi99horvitz.pdf); Clippy's failure — [Office Watch](https://office-watch.com/2026/microsoft-clippy-history-copilot/); Mico's design response — [Euronews/AP](https://www.euronews.com/2025/10/26/microsoft-hopes-mico-succeeds-where-clippy-failed-as-tech-companies-warily-add-personality)
- Manipulative emotional tactics raise short-term engagement but cause anger and long-term risk — [De Freitas et al. 2025](https://arxiv.org/abs/2508.19258v3)
- psutil cannot read CPU temperature on Windows; browser tabs aren't visible as processes — [psutil docs](https://psutil.readthedocs.io/en/latest/#sensors); [first-hand, this PC, 8 Dec 2026]

### Inferences
**What makes it strong (the conditions):**
1. Grounded: each feeling shows its reading (number, threshold, duration, top process) on screen at the same time.
2. Actionable: each spoken line carries one concrete offer AKASHA can actually carry out through its existing tools and `policy.decide()` (close app → CONFIRM; energy saver; save file).
3. Rate-limited and attention-aware: ambient first, toast second, voice only when urgent + actionable; hysteresis, cooldowns, daily budget; silent in full-screen, meetings and Akashvani dictation.
4. Honest wording: "working very hard", not "overheating"; "Brave: 26 processes, 2.4 GB", not "too many tabs"; attributes AKASHA's own load to itself.
5. User-serving framing, no guilt: "so you don't lose your work", never "I'm suffering".
6. Separate body state from relationship mood: system strain never makes AKASHA less patient with the user.
7. Controllable: off/quiet/chatty, per-trigger mutes, "why did you say that?".
8. Evaluated: a small A/B test with behaviour as the outcome, plus a guilt check.

**What makes it a gimmick (avoid):** "soul" claims taken literally; feelings with no reading behind them; frequent spoken lines with no offer; complaining about load AKASHA itself caused; template lines that repeat word for word; a diary that says it missed the user.

**Suggested 60-second demo:** ask AKASHA to generate an image → the Nāḍī widget turns amber with "CPU 97% for 35 s — that's me drawing your picture, back to normal in ~20 s" (honest self-attribution) → open a heavy browser session → toast: "Brave is using 2.4 GB across 26 processes. Close it?" → "yes" runs through the CONFIRM tier → unplug the charger at a low battery level with unsaved Notepad text → spoken: "Battery 18%, about 35 minutes left, and your notes aren't saved. Save them to Documents?" → click the reading to show "why I said that".

### Gaps
- No empirical evidence yet from AKASHA's own users; the verdict rests on adjacent studies (robots, light bulbs, companion apps), not on device-health personas specifically.
- Whether "Nāḍī"/pulse framing lands with Indian audiences or juries is untested.
