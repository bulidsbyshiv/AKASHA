# Webcam hand-gesture control for AKASHA (Windows desktop AI assistant): state of the art, papers, design rules, and a 6-day build-and-evaluate blueprint

Research date: 8 Dec 2026. Scope: RGB laptop webcam only (no depth sensor), Python on Windows 11, integrated with AKASHA's voice pipeline. Deadline: Monday 14 Dec 2026.

> **Important local finding for the report writer:** AKASHA **already contains a gesture module** written by a teammate (Vedant): `akasha_core/gesture/gesture_server.py` (MediaPipe Tasks GestureRecognizer, WebSocket on `ws://localhost:8765`), a bundled `gesture_recognizer.task` model, `face_auth.py`, and `akasha_electron/ui/gesture_panel.html`. Electron's `main.js` starts it as a child process. The 6-day plan should therefore **upgrade and integrate** this module, not start from scratch. The module has design problems (listed under Key question 4) that the research below directly addresses.

---

## 1. State of the art for RGB-webcam hand-gesture recognition, and the Python/Windows package status

### Takeaway
For a 6-day Windows/Python project, Google MediaPipe is the clear choice. Its Hand Landmarker / Gesture Recognizer (Tasks API) gives 21 hand landmarks plus 7 built-in static gestures, runs in milliseconds on a CPU, and is **already installed and working** in AKASHA's venv (mediapipe 1.0.1 on Python 3.11.9; measured ~7.7 ms/frame on this PC). The legacy `mp.solutions` API is gone in current releases, so most online tutorials and Indian "virtual mouse" papers can't be copied as they are. HaGRID (large static-gesture dataset with YOLO and ResNet models) and Jester (dynamic gestures) are the main alternatives. Both are heavier and only make sense as "future work" or as citations.

### Cited Findings
**MediaPipe Hands (the underlying model)**
- The original paper is "MediaPipe Hands: On-device Real-time Hand Tracking" by Zhang, Bazarevsky, Vakunov, Tkachenka, Sung, Chang and Grundmann (Google), arXiv 2006.10214, June 2020, at a CVPR 2020 workshop. Its two-stage pipeline is a palm detector followed by a hand-landmark model that predicts the hand skeleton from a single RGB camera in real time — [arXiv 2006.10214](https://arxiv.org/abs/2006.10214)
- Palm detector ablation in the same paper: average precision is 86.22% with no decoder and cross-entropy loss, and 95.7% with a decoder and focal loss. The landmark-model error (MSE normalised by palm size) is 16.1% when trained on real images only, 25.7% on synthetic only, and 13.4% on both combined — [arXiv 2006.10214 (PDF, Tables 1–2)](https://arxiv.org/pdf/2006.10214)
- Landmark model size and speed (Table 3), with latency given for Pixel 3 / Samsung S20 / iPhone 11 on the TFLite GPU backend:

  | Model | Parameters | MSE | Latency (Pixel 3 / Samsung S20 / iPhone 11) |
  |---|---|---|---|
  | Light | 1 M | 11.83 | 6.6 / 5.6 / 1.1 ms |
  | Full | 1.98 M | 10.05 | 16.1 / 11.1 / 5.3 ms |
  | Heavy | 4.02 M | 9.817 | 36.9 / 25.8 / 7.5 ms |

  The authors chose the Full model as the best trade-off between quality and speed — [arXiv 2006.10214 (PDF, Table 3)](https://arxiv.org/pdf/2006.10214)
- The palm detector runs again only when the landmark model's hand-presence confidence drops below a threshold. Otherwise the hand is tracked from the previous frame, which is why per-frame cost is low while a hand stays in view — [arXiv 2006.10214 (PDF)](https://arxiv.org/pdf/2006.10214)
- Their in-house gesture dataset has 10K images from only 30 people with limited background variation. The paper's own gesture demo is rule-based: each finger's state (bent or straight) is computed from accumulated joint angles, and the set of finger states is mapped to gestures — [arXiv 2006.10214 (PDF)](https://arxiv.org/pdf/2006.10214)

**MediaPipe Gesture Recognizer (Tasks API)**
- Built-in ("canned") gesture classes: `None, Closed_Fist, Open_Palm, Pointing_Up, Thumb_Down, Thumb_Up, Victory, ILoveYou` — [Google AI Edge – Gesture Recognizer](https://developers.google.com/edge/mediapipe/solutions/vision/gesture_recognizer)
- Inside the model bundle:
  - a hand-landmark bundle: palm detection plus a 21-keypoint landmark model;
  - a gesture-classification bundle: a gesture embedding model that produces a feature vector, followed by a lightweight classifier.

  You can bundle a custom classifier alongside it. When both recognise a gesture, the custom result wins. The classifier input is 192×192 or 224×224, float16 — [Google AI Edge – Gesture Recognizer](https://developers.google.com/edge/mediapipe/solutions/vision/gesture_recognizer)
- Running modes:
  - `IMAGE` (single images);
  - `VIDEO` (synchronous video frames);
  - `LIVE_STREAM` (asynchronous, results come back through a callback).

  Defaults: `num_hands=1`, and min hand detection, presence and tracking confidence are all 0.5. Output per hand: gestures (category + score), handedness, 21 normalised landmarks, and 21 world landmarks in metres. Handedness assumes an un-mirrored image, so a mirrored image reports the opposite hand — [Google AI Edge – Gesture Recognizer](https://developers.google.com/edge/mediapipe/solutions/vision/gesture_recognizer)
- Google's published benchmark (Pixel 6) is 16.76 ms average latency on the CPU and 20.87 ms on the GPU. It is available for Python, Web, Android, iOS and Flutter — [Google AI Edge – Gesture Recognizer](https://developers.google.com/edge/mediapipe/solutions/vision/gesture_recognizer)
- **Local measurement on the AKASHA PC (this session):**
  - Setup: mediapipe 1.0.1, Python 3.11.9, `GestureRecognizer` in `VIDEO` mode with the repo's `gesture_recognizer.task`, 640×480 frames, 24 logical CPUs.
  - Result: median **7.7 ms** per frame, p95 **8.3 ms** (110 frames after warm-up).
  - Caveat: the frames were random noise with no hand in view, so this covers mostly palm detection. With a hand present, the landmark, embedding and classifier models also run.
  - Source: local benchmark run on `C:\Users\Admin\Documents\AKASHA_Repo\.venv`.

**Python package status on Windows**
- The latest mediapipe on PyPI is **1.3.0 (3 Dec 2026)**:
  - Its Windows wheel is `mediapipe-1.3.0-py3-none-win_amd64.whl` (27.5 MB). It is tagged for generic Python 3 (`py3-none`), not built separately for each Python version, and a `win_arm64` wheel also exists.
  - The classifiers list Python 3.9–3.14.
  - Recent history: 1.0.0 (27 Jul 2026), 1.0.1 (14 Aug 2026), 1.1.0 (6 Oct 2026), 1.2.0 (27 Oct 2026), 1.2.3 (11 Nov 2026). The last 0.10.x release is 0.10.35 (27 Apr 2026).

  — [PyPI – mediapipe](https://pypi.org/project/mediapipe/)
- AKASHA's venv: Python **3.11.9**, mediapipe **1.0.1**, opencv-python **5.0.0.93**. In mediapipe 1.0.1, `hasattr(mediapipe, "solutions")` is **False**, while `mediapipe.tasks.python.vision.GestureRecognizer` and `HandLandmarker` exist — local check in this session (`pip show`, plus an import test)
- The legacy `mp.solutions` API:
  - Google ended support for MediaPipe Legacy Solutions on 1 March 2023 — [MediaPipe Solutions guide](https://developers.google.com/edge/mediapipe/solutions/guide)
  - A Japanese guide says `mp.solutions.hands` is no longer in the pip package from 0.10.30 onward and that old samples fail on 1.1.0 — [Qiita (lefirea)](https://qiita.com/lefirea/items/968e1433c3b49b41af7c)
  - Another tutorial site claims it was removed at 0.10.0, which conflicts with the Qiita date — [theneuralbase](https://theneuralbase.com/mediapipe/learn/beginner/import-errors-version-mismatch/)
  - Exact removal version: unconfirmed. Either way, it is absent in the installed 1.0.1.
- `mediapipe-model-maker` (Google's tool for training custom gestures) is stale:
  - Latest version 0.2.1.4, released 22 Apr 2024, marked "3 - Alpha".
  - Its classifiers list Python 3.8, 3.9 and 3.10 only.

  — [PyPI – mediapipe-model-maker](https://pypi.org/project/mediapipe-model-maker/)

**Alternatives**
- **HaGRID / HaGRIDv2:**
  - HaGRIDv2-1M has 1,086,158 FullHD RGB images of 65,977 unique people, with 33 gesture classes plus `no_gesture`, split by subject into 76% train, 9% validation and 15% test.
  - The classes include `palm, stop, like, dislike, fist, mute, ok, one, point, peace, call, rock, grabbing, timeout, xsign, take_picture, hand_heart` and others.
  - HaGRID v1 (2022) had 552,992 images in 18 classes. A 512 px "lightweight" version is 119.4 GB.
  - Licence: a CC BY-SA 4.0 variant.

  — [HaGRID GitHub](https://github.com/hukenovs/hagrid)
- HaGRID's pretrained models, from the same repo:
  - Gesture detectors (mAP): YOLOv10x 89.4, YOLOv10n 88.2, SSDLite-MobileNetV3-Large 72.7.
  - Hand detectors (mAP): YOLOv10x 88.8, YOLOv10n 87.9.
  - Full-frame classifiers (F1): ResNet18 98.3, ResNet152 98.6, ConvNeXt-base 96.4, ViT-B/16 91.7, MobileNetV3-large 93.4, MobileNetV3-small 86.7.
  - A dynamic-gesture recogniser trained only on static HaGRIDv2 gestures was released on 27 Feb 2025 (ai-forever/dynamic_gestures).
  - Papers: HaGRIDv2 [arXiv 2412.01508](https://arxiv.org/abs/2412.01508); HaGRID [arXiv 2206.08219](https://arxiv.org/abs/2206.08219).

  — [HaGRID GitHub](https://github.com/hukenovs/hagrid)
- **Jester (dynamic gestures):**
  - Materzynska et al., ICCV Workshops 2019 (TwentyBN).
  - 148,092 labelled video clips in 27 classes of people gesturing in front of a laptop camera or webcam, for example "Swiping Left", "Thumb Up" and "Doing other things".
  - Split: 118,562 train / 14,787 validation / 14,743 test.

  — [Jester paper (ICCVW 2019)](https://openaccess.thecvf.com/content_ICCVW_2019/papers/HANDS/Materzynska_The_Jester_Dataset_A_Large-Scale_Video_Dataset_of_Human_Gestures_ICCVW_2019_paper.pdf)
- Qualcomm now distributes Jester for research use (22.8 GB). Sources disagree on the number of crowd actors: over 1,300 on Qualcomm's page, over 3,300 in its download instructions — [Qualcomm – Jester](https://www.qualcomm.com/developer/software/jester-dataset)
- **Landmark-based classifiers, the practical DIY route:**
  - The widely copied `hand-gesture-recognition-using-mediapipe` repo (Kazuhito00, Apache-2.0) classifies hand signs with a small MLP over the keypoints.
  - It classifies dynamic "finger gestures" from the fingertip's recent path with an MLP, or optionally an LSTM.
  - Training data is logged live: press `k` or `h`, then a digit 0–9, to append labelled rows to a CSV.
  - It pins the old mediapipe 0.8.4, so the code would need porting to the Tasks API.

  — [Kazuhito00 GitHub](https://github.com/Kazuhito00/hand-gesture-recognition-using-mediapipe)
- An IEEE paper on MediaPipe Holistic + LSTM reports 93.3% average accuracy on nine full-body/arm gestures. This figure comes from a search-result summary; the full text was not read — [IEEE Xplore 10318885](https://ieeexplore.ieee.org/document/10318885/)

### Inferences
- **Use the Tasks API Gesture Recognizer (already in the repo) for the static gestures.** Add a small rule-based layer on the 21 landmarks for:
  - swipe (wrist or palm-centre speed);
  - pinch (thumb tip 4 to index tip 8 distance, divided by palm size 0–9);
  - a pointing fingertip position.

  This needs no training and no Model Maker, which would need a Python ≤3.10 environment or Colab and is effectively unmaintained.
- If the team wants one custom gesture (e.g. "finger on lips = mute"), the safest approach is a Kazuhito00-style MLP trained on the landmark vectors in the existing venv (scikit-learn is enough), not Model Maker.
- Because the new wheels are tagged `py3-none`, Python-version compatibility is no longer the usual Windows install problem. The remaining risks are pinning (requirements.txt has `mediapipe` and `opencv-python` unpinned) and tutorials that use `mp.solutions`. Pin `mediapipe==1.0.1` (the version actually tested) for the demo.
- HaGRID's ResNet/YOLO models are more accurate on its own benchmark but much heavier than MediaPipe. They are worth citing in the literature review ("state of the art on a 1M-image benchmark") but not worth integrating in 6 days.

### Gaps
- I could not retrieve Google's Model Maker gesture-customization guide: the dataset format, the required `none` class, per-class image counts and example accuracy. The URL served overview content instead.
- No official Google statement was found on the exact mediapipe version that removed `mp.solutions`.
- No official Google benchmark for the Gesture Recognizer on a laptop/desktop x86 CPU. Only the Pixel 6 figure exists, plus my no-hand local measurement. Latency **with a hand in view** still needs measuring on Day 1.

---

## 2. Research papers and HCI design guidelines (multimodal voice+pointing, Midas touch, fatigue, false activations)

### Takeaway
The academic framing is strong and well established:
- **Bolt's "Put-That-There" (1980):** speech and pointing make up for each other's weaknesses.
- **Jacob's "Midas touch" (1990):** an always-on input channel triggers commands the user never intended. Dwell time, rather than an instant trigger, is the classic fix.
- **Hincapié-Ramos et al.'s "Consumed Endurance" (2014):** mid-air interaction tires the arm ("gorilla arm"), and this can be measured.
- **Wachs et al. (2011, CACM):** a list of requirements for vision-based hand-gesture applications.
- **Real-world false positives:** an ordinary gesture recogniser exposed to everyday background movement fired a false positive about every 5 seconds per participant.

Recent "MediaPipe virtual mouse" papers, mostly in Indian journals, report 88–96% accuracy but with weak, often unreported evaluation protocols. AKASHA can stand out by actually measuring things properly.

### Cited Findings
**Classic multimodal and HCI papers**
- Richard A. Bolt, "'Put-that-there': Voice and gesture at the graphics interface", SIGGRAPH '80, pp. 262–270, DOI 10.1145/800250.807503. The user moves shapes on a large wall display:
  - simultaneous pointing lets speech use pronouns ("that", "there"), so commands are more natural and shorter;
  - speech in turn makes pointing more precise as a way of referring to things.

  — [MIT Media Lab PDF](https://www.media.mit.edu/speech/papers/1980/bolt_SIGGRAPH80_put-that-there.pdf); [SIGGRAPH History Archive](https://history.siggraph.org/?p=106462)
- The later write-up of the Put-That-There work assumed speech recognition would never be 100% accurate. It relied on redundant input channels and on spoken questions to settle ambiguous input — [search summary of MIT/ACM records](https://www.media.mit.edu/publications/put-that-there-voice-and-gesture-at-the-graphics-interface/)
- Robert J. K. Jacob, "What You Look At Is What You Get: Eye Movement-Based Interaction Techniques", CHI '90, pp. 11–18, introduced the **Midas Touch** problem: an always-on input (gaze) makes every glance a potential command. Jacob found dwell time more practical than blinks or button presses for selection — [bibtex record](https://bibtex.github.io/CHI-1990-Jacob.html); [Wikipedia – Robert J. K. Jacob](https://en.wikipedia.org/wiki/Robert_J._K._Jacob). These are secondary sources; the ACM full text was not fetched.
- Hincapié-Ramos, Guo, Moghadasian, Irani, "Consumed Endurance: A Metric to Quantify Arm Fatigue of Mid-air Interactions", CHI 2014, pp. 1063–1072, DOI 10.1145/2556288.2557130:
  - CE = interaction time ÷ the endurance time computed from a biomechanical model of the arm;
  - it can be captured with camera-based skeleton tracking;
  - it correlates strongly with the Borg CR10 perceived-exertion scale.

  — [U. Manitoba HCI lab](https://hci.cs.umanitoba.ca/publications/details/consumed-endurance-a-metric-to-quantify-arm-fatigue-of-mid-air-interactions); [bibtex](https://bibtex.github.io/CHI-2014-Hincapie-RamosGMI.html)
- Later work (NICER, ACM TOG 2024) notes that CE is limited at predicting the effort of the low-intensity activity typical of mid-air computer use — [arXiv 2406.08875](https://www.arxiv.org/pdf/2406.08875)
- Wachs, Kölsch, Stern, Edan, "Vision-based hand-gesture applications", *Communications of the ACM* 54(2):60–71, 2011:
  - requirements depend on the application (an entertainment system needs less accuracy than a surgical one);
  - hand detection is hard because of hand shape, variable lighting, skin colour and hand size.

  — [dblp](https://dblp.uni-trier.de/rec/journals/cacm/WachsKSE11.html); [author copy (NPS)](https://calhoun.nps.edu/bitstream/10945/52012/1/Kolsh_Vision-Based_Hand-Gesture_p60-wachs.pdf). The full requirements list was not retrieved (CACM returned 403).

**False activations**
- "A Dataset of Naturally Occurring, Whole-Body Background Activity to Reduce Gesture Conflicts" (arXiv 1509.06109):
  - a gesture recogniser run on natural background activity gave one false positive every **5.1 seconds** per participant;
  - the main causes were reaching for or handling objects, gesticulating, touching, repositioning and stretching.

  — [arXiv 1509.06109](https://arxiv.org/pdf/1509.06109)
- A gesture-recognition patent reports 1.21 false alarms per minute on 17 minutes of "intensive non-gesture hand activity". It notes the rate is much lower in real use because users keep their hands down most of the time — [USPTO 10488939](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/10488939)

**Recent MediaPipe "virtual mouse" / PC-control papers (mostly Indian journals; evaluation quality is weak)**
- Aswani, Banala, Kanchapogu, Sirikonda, "Real-Time Hand Gesture Recognition for Markerless Virtual Mouse Control Using MediaPipe Landmarks", IJRASET, 26 Mar 2026, DOI 10.22214/ijraset.2026.78823:
  - rule-based geometry on the 21 landmarks;
  - reports over 92% overall accuracy and click reliability over 90%;
  - per action: cursor ~95%, left click ~92%, right click ~90%, scroll ~88%;
  - 25–40 FPS;
  - **no number of participants or trials is reported**, and the abstract and introduction contradict each other.

  — [IJRASET](https://www.ijraset.com/research-paper/real-time-hand-gesture-recognition-for-markerless-virtual-mouse-control)
- A MediaPipe touchless-interface paper reports 92.8% gesture accuracy and 47 ms average latency. This comes from a search snippet only; the full text was not verified — [IJARST PDF](http://www.ijarst.in/public/uploads/paper/441911776483623.pdf)
- Multimodal voice + gesture desktop systems are mostly student or conference-level work:
  - "Gestura" (ICCSCE 2025, Atlantis Press): MediaPipe + OpenCV gestures with Vosk speech recognition. Described from a search summary only — [Atlantis Press ICCSCE 2025](https://www.atlantis-press.com/proceedings/iccsce-25/126017451)
  - IRJET "Lyra" and "Virtual Mouse Using Hand Gesture with Voice Assist" make qualitative claims only.

**Elicitation (how to pick gestures)**
- Vatavu, "User-Defined Gestures for Free-Hand TV Control", EuroITV 2012, pp. 45–48, DOI 10.1145/2325616.2325626. It ran a guessability (elicitation) study with agreement analysis to derive free-hand gestures for basic TV tasks, plus design guidelines — [PDF](https://mintviz.usv.ro/publications/euroitv2012.pdf)

### Inferences
Design rules for AKASHA, derived from the sources above:
- **Small vocabulary.** Use 5–7 commands, mostly MediaPipe's canned gestures. Fewer gestures means fewer confusions and less to learn.
- **Clutch, i.e. explicit activation** (the Midas-touch fix):
  - gestures that change anything only act while "armed";
  - arm with a deliberate, rare gesture (e.g. hold `ILoveYou` or `Open_Palm` for ~0.5 s) or a voice cue;
  - disarm automatically after ~5 s of inactivity.
- **Dwell / hold time.** Hold a pose for 300–600 ms before it fires (Jacob's dwell idea). The existing code's 5 frames (~165 ms) is short for "always on".
- **Hysteresis.** Enter a gesture only above a high score (e.g. ≥0.7) and leave it below a lower one (e.g. <0.5), so it doesn't flicker at the boundary.
- **Cooldown.** After firing, ignore input for ~1–1.5 s. The same gesture must be released ("None", or the hand leaves the view) before it can fire again.
- **Feedback.** The UI shows a visible state (armed, recognising "Thumb_Up" 60%…, fired), through the existing orb or live panel. Speech confirms only for state-changing actions.
- **Confirmation tiers stay authoritative.** A gesture can answer an existing yes/no prompt. It must never escalate privileges (no ADMIN via gesture, no face-unlock for admin). BLOCKED stays blocked.
- **Fatigue.** Keep interactions short and discrete with the elbow resting, so there is no continuous mid-air pointing for long stretches. Mention gorilla arm (Consumed Endurance) as the reason continuous virtual-mouse control is a secondary feature.
- **Lighting and background.** Test in dim and backlit conditions (Wachs et al.). Show "hand not detected — check lighting" when presence confidence stays low.
- **Novelty for the viva.** Most comparable student papers report accuracy without a protocol. AKASHA can differentiate itself by reporting a confusion matrix, latency, false activations per hour, SUS and NASA-TLX (see Key question 5).

### Gaps
- Wachs et al.'s full requirements list could not be retrieved (paywall/403); the NPS author PDF should be checked by the team.
- No widely used standard metric for "false activations per hour" in webcam gesture interfaces was found. Comparable figures are per-second or per-minute rates from other sensors.
- I didn't find a peer-reviewed 2022–2026 study (CHI/UIST level) that evaluates a **voice + webcam-gesture desktop assistant** with a user study. The multimodal desktop papers found are low-tier.
- Baudel and Beaudouin-Lafon's "Charade" (1993, the "immersion syndrome") was not retrieved this session.

---

## 3. Gesture vocabulary for a voice assistant (with evidence)

### Takeaway
Map AKASHA's few, high-value "interrupt and confirm" moments to the gestures MediaPipe recognises out of the box, which are also conventional symbols:
- open palm = stop;
- thumbs up = yes;
- thumbs down = no;
- ILoveYou or a raised palm = wake.

Add swipes for slides/tabs and a Bolt-style deictic "point + 'what is this?'" as the showpiece. Keep pinch/virtual mouse and pinch-volume as optional extras because of fatigue and false-activation risk.

### Cited Findings
- The MediaPipe canned set is `Open_Palm, Closed_Fist, Pointing_Up, Thumb_Up, Thumb_Down, Victory, ILoveYou` (+ `None`) — [Google AI Edge – Gesture Recognizer](https://developers.google.com/edge/mediapipe/solutions/vision/gesture_recognizer)
- HaGRIDv2's 33 classes were chosen for device control and include `stop`, `palm`, `like`, `dislike`, `mute`, `point`, `call`, `timeout`, `xsign`, `take_picture` and `grabbing`, plus `no_gesture`. These are a reasonable proxy for "conventional" control gestures — [HaGRID GitHub](https://github.com/hukenovs/hagrid)
- Jester's dynamic classes, recorded in front of laptop webcams, include "Swiping Left", "Thumb Up" and the negative class "Doing other things" — [Jester paper](https://openaccess.thecvf.com/content_ICCVW_2019/papers/HANDS/Materzynska_The_Jester_Dataset_A_Large-Scale_Video_Dataset_of_Human_Gestures_ICCVW_2019_paper.pdf)
- Samsung Galaxy S4 "Air Gesture" (2013) used a sensor above the screen:
  - wave to answer a call (on speaker);
  - swipe to scroll pages or a photo gallery.

  — [TechCrunch review](https://techcrunch.com/2013/04/23/samsung-galaxy-s4-review-the-s-stands-for-super-not-simple); [Samsung support](https://www.samsung.com/hk_en/support/mobile-devices/what-is-air-gesture-and-when-i-use-air-gesture-menu/)
- Apple Vision Pro: look at an element, then tap thumb and index finger together to select. Pinch and hold gives more options; pinch and drag scrolls — [Apple Support 117741](https://support.apple.com/en-asia/117741)
- Apple's HIG tells developers to support indirect gestures performed with the hands resting in the lap or at the sides — [Apple HIG – Designing for visionOS](https://developer.apple.com/design/human-interface-guidelines/designing-for-visionos). Only an excerpt was visible.
- Pfeuffer's Gaze + Pinch principle: the eyes select and the hands manipulate, and gaze only counts at the moment a pinch registers, which avoids erratic behaviour — [Pfeuffer, Medium](https://medium.com/antaeus-ar/design-principles-issues-for-gaze-and-pinch-interaction-a95e251169ae)
- Bolt (1980): pointing + speech ("put **that** **there**") resolves deictic references — [Bolt PDF](https://www.media.mit.edu/speech/papers/1980/bolt_SIGGRAPH80_put-that-there.pdf)
- Elicitation (guessability) studies with agreement analysis are the standard way to justify a gesture set with user evidence — [Vatavu 2012](https://mintviz.usv.ro/publications/euroitv2012.pdf)

### Inferences
Recommended AKASHA gesture vocabulary. Risk tiers use AKASHA's own `policy.decide()` tiers.

| # | Gesture (detector) | AKASHA action | Why / evidence | Guard |
|---|---|---|---|---|
| 1 | `Open_Palm` held ~0.4 s (canned) | **Stop speaking / cancel** current TTS, or stop Akashvani listening | Universal "stop" sign (HaGRID `stop`/`palm`); AKASHA's TTS is already interruptible | SAFE; works even when not armed, because stopping is always safe |
| 2 | `Thumb_Up` held ~0.5 s (canned) | **"Yes"** to a pending confirmation | Conventional "like" (HaGRID `like`, Jester "Thumb Up") | Only active while `pipeline` has a pending yes/no; CONFIRM tier only, never ADMIN; announce "Confirmed by gesture" |
| 3 | `Thumb_Down` held ~0.5 s (canned) | **"No / cancel"** pending confirmation | HaGRID `dislike` | Same as above |
| 4 | `ILoveYou` held ~0.6 s (canned) | **Wake / start listening** (alternative to saying "Akasha") | Rare in everyday hand activity, so few false wakes (to be measured) | Cooldown 2 s |
| 5 | `Pointing_Up` / index pointing + voice "what is this?" | **Deictic describe**: fingertip → screen position (cursor), crop the screenshot around it → `describe_screen`/vision model | Put-That-There; Gaze+Pinch "eyes select, hands act" analogue | Fingertip-to-screen mapping is approximate: drive the mouse cursor with the fingertip (smoothed) and use the cursor position, so the user sees what "this" is |
| 6 | Swipe left/right (rule on landmarks: palm-centre x-velocity) | **Previous/next slide** in PowerPoint, or browser tab | Air Gesture swipe, Jester "Swiping Left/Right" | Armed only; ignore the return stroke (block the opposite direction for ~0.6 s); require an open hand |
| 7 (optional) | Pinch (thumb 4 – index 8 distance) | Click (virtual mouse) / pinch-distance **volume** | Vision Pro pinch | Arm fatigue (CE), so demo briefly only |
| 8 (optional, custom) | Index finger on lips (HaGRID `mute`-style; needs a custom landmark MLP or face + hand rule) | Mute mic / "be quiet" | HaGRID has a `mute` class | Stretch goal only |

- Do **not** keep the existing mapping (Thumb_Up → "Pinch Out" → Win+Up maximise; Thumb_Down → minimise; Victory → scroll down; Pointing_Up → scroll up). It wastes the two most meaningful gestures (yes/no) on window maximise/minimise, and `ILoveYou` is merged into Open Palm.
- `Closed_Fist` could be the "disarm / camera pause" gesture, or be left unmapped as a deliberate "rest" pose.

### Gaps
- There is no published elicitation study specifically for webcam gestures with a *voice assistant on a laptop*, so the mapping above rests on convention and on the datasets' class choices, not on agreement scores. A 5-person mini-elicitation (ask "what gesture would you use to make it stop talking?") would give AKASHA its own evidence.
- I didn't verify the exact hand pose of HaGRID's `mute` class (assumed to be finger-on-lips).
- Pixel 4 Motion Sense's gesture set (e.g. wave to skip songs) was not verified this session.

---

## 4. Integration architecture (camera loop, debouncing, events to backend/UI, CPU budget, privacy), including an audit of AKASHA's existing gesture module

### Takeaway
AKASHA already has the right skeleton:
- a separate Python process (`gesture_server.py`) running MediaPipe `LIVE_STREAM`;
- an OpenCV capture thread;
- a WebSocket broadcast to Electron.

But it acts on the PC directly through `pyautogui`, bypassing AKASHA's pipeline, security policy and audit log. It also has weak debouncing (5 frames, no arming or cooldown), a semantically odd mapping, and isn't connected to the main v2.4 UI. The fix is to keep the process and turn its output into **events** that go through the pipeline, using the same confirmation/policy path as voice and text.

### Cited Findings (local repository evidence)
- `gesture_server.py` uses `mediapipe.tasks` `GestureRecognizer` in `RunningMode.LIVE_STREAM` with `result_callback=on_result`. Settings: `num_hands=1`, detection and presence confidence 0.5, `min_tracking_confidence=0.4` ("lowered from 0.5"). WebSocket server on `localhost:8765`; it prints `[READY]` — [gesture_server.py, L349–357, L464–465](C:/Users/Admin/Documents/AKASHA_Repo/akasha_core/gesture/gesture_server.py)
- Mapping table `MP_TO_AKASHA` — [gesture_server.py L65–74](C:/Users/Admin/Documents/AKASHA_Repo/akasha_core/gesture/gesture_server.py):
  - Thumb_Up → "Pinch Out", Thumb_Down → "Pinch In";
  - Victory → "Two Finger Scroll", Pointing_Up → "Point Up";
  - ILoveYou → "Open Palm".
- Tuning: `SWIPE_FRAMES=8`, `SWIPE_THRESH=0.12` (normalised wrist x-delta), `HOLD_FRAMES=5` (~165 ms at 30 fps) — [gesture_server.py L77–79](C:/Users/Admin/Documents/AKASHA_Repo/akasha_core/gesture/gesture_server.py)
- Actions run **inside the MediaPipe callback through `pyautogui`** (Ctrl+Tab / Ctrl+Shift+Tab, scroll ±500, Win+Up / Win+Down). Nothing goes to AKASHA's backend, so there is no `policy.decide()` and no audit-log entry — [gesture_server.py L249–268](C:/Users/Admin/Documents/AKASHA_Repo/akasha_core/gesture/gesture_server.py)
- The only repeat guard is `gesture != _last_fired`. There is no time-based cooldown and no arming state — [gesture_server.py L249](C:/Users/Admin/Documents/AKASHA_Repo/akasha_core/gesture/gesture_server.py)
- Timestamps are synthetic (`ts += 33` per frame), not measured times — [gesture_server.py L397–398](C:/Users/Admin/Documents/AKASHA_Repo/akasha_core/gesture/gesture_server.py)
- Frames are mirrored (`cv2.flip(frame, 1)`) **before** recognition. Per Google's docs, handedness labels then refer to the opposite hand — [gesture_server.py L370](C:/Users/Admin/Documents/AKASHA_Repo/akasha_core/gesture/gesture_server.py); [Google AI Edge docs](https://developers.google.com/edge/mediapipe/solutions/vision/gesture_recognizer)
- Face recognition (`face_auth.recognize`) runs on every 5th frame and broadcasts `face_status` with `is_admin` — [gesture_server.py L374–388](C:/Users/Admin/Documents/AKASHA_Repo/akasha_core/gesture/gesture_server.py)
- The preview is a separate OpenCV window (`cv2.imshow`), showing landmarks and a "LIVE" HUD — [gesture_server.py L156–186, L408–413](C:/Users/Admin/Documents/AKASHA_Repo/akasha_core/gesture/gesture_server.py)
- Electron `main.js` spawns `gesture_server.py` as a child process — [main.js L15, L197–211](C:/Users/Admin/Documents/AKASHA_Repo/akasha_electron/main.js)
- Only `gesture_panel.html` connects to `ws://localhost:8765`. The main v2.4 UI (`index.html`) talks to the API (`/chat`, `/voice/chat`, `/chats/...`) but has no gesture WebSocket connection — [gesture_panel.html L1322–1330](C:/Users/Admin/Documents/AKASHA_Repo/akasha_electron/ui/gesture_panel.html); [index.html L1977, L2035](C:/Users/Admin/Documents/AKASHA_Repo/akasha_electron/ui/index.html)
- `requirements.txt` lists `mediapipe` and `opencv-python` unpinned, under "Gesture & face module (Vedant)" — [requirements.txt L37–39](C:/Users/Admin/Documents/AKASHA_Repo/requirements.txt)
- AKASHA's conventions (from the project notes):
  - every action goes to `data/security_audit.log`;
  - `policy.decide()` returns allow / confirm / deny;
  - the admin password is PBKDF2;
  - destructive commands are BLOCKED even for admin;
  - Whisper runs on the CPU on this PC.

  — [CLAUDE.md](C:/Users/Admin/Documents/AKASHA_Repo/CLAUDE.md)
- Measured MediaPipe cost on this PC: ~7.7 ms/frame median with no hand in view — local benchmark (Key question 1)

### Inferences
Target architecture: an upgrade, not a rewrite.
1. **Gesture process.** Keep `gesture_server.py` as a separate process; this isolates crashes and keeps the camera off the FastAPI event loop.
   - The capture thread reads frames at 640×480. Use **real timestamps** (`time.monotonic_ns()//1_000_000`), which must increase monotonically for LIVE_STREAM.
   - Run inference at **15 FPS while idle** (no hand) and **30 FPS while a hand is present**, and drop frames rather than queue them.
2. **Gesture state machine** (pure Python, unit-testable with recorded landmark sequences): `IDLE → CANDIDATE(g, t0) → FIRED → COOLDOWN → IDLE`.
   - Fire when the same label's score stays ≥ 0.7 for the dwell time (300–600 ms, per gesture).
   - Leave the gesture when the score drops below 0.5 or the hand is gone for over 200 ms.
   - Cooldown 1–1.5 s, and the gesture must be released before it can fire again.
   - Keep an **ARMED** flag: armed by `ILoveYou` or `Open_Palm`, or automatically while a yes/no prompt is pending; disarmed after 5 s idle.
   - Safe gestures (Open_Palm = stop) bypass arming.
3. **Events, not actions.** Replace the `pyautogui` calls with `POST http://127.0.0.1:8000/gesture`, sending `{"gesture": "thumb_up", "score": 0.93, "t_frame": ..., "t_fire": ...}`.
   - The backend maps each gesture to an intent: `stop_speaking`, `confirm_yes`, `confirm_no`, `wake`, `next_slide`, `describe_here`.
   - It runs the intent through the same `AKASHAPipeline` path (pending-confirmation handler, `policy.decide()`, audit log with `source="gesture"`). Tools like `next_slide` remain registered tools.
   - This keeps the "honesty" and security architecture intact, and the live panel's "What AKASHA did" automatically shows gesture actions.
4. **UI.** Connect `index.html` to `ws://localhost:8765`, or relay through the backend's existing event channel, for:
   - (a) a camera-on indicator (a red dot in the top bar);
   - (b) a small preview canvas of the landmarks. Send **only the 21 landmark coordinates** over the WebSocket, not video, and draw the skeleton in the UI, so no frames leave the gesture process;
   - (c) gesture state ("armed", "Thumb up… 70%", "✓ yes");
   - (d) a mode switch in the left column next to Akashvani.

   The OpenCV `imshow` window can stay as a debug option.
5. **Voice integration.**
   - `Open_Palm` → the TTS stop/barge-in function already used by Akashvani.
   - `Thumb_Up`/`Thumb_Down` → the same code path as a typed "yes"/"no" for `pipeline.pending`.
   - `ILoveYou` → the same as detecting the wake word (opens the follow-up window).
   - Deictic: while the index finger is pointing, map the fingertip to the cursor (relative mapping plus smoothing, e.g. a One-Euro filter; that filter was not source-checked this session). When the transcript matches "what is this / yeh kya hai", crop the screenshot around the cursor and call the vision tool.
6. **CPU budget.**
   - Whisper (CPU) and Ollama (GPU) are the heavy loads.
   - At about 8–20 ms per frame, 15–30 FPS uses roughly 12–60% of one core. That is acceptable on a 24-thread CPU, but **lower to ~10 FPS while Whisper is transcribing** and while sd-turbo (CPU) generates images.
   - Check with Task Manager plus a per-frame latency log.
7. **Privacy.**
   - Everything is processed locally, and no frames are written to disk (evaluation logs store landmarks and labels only).
   - The camera indicator is always visible when the camera is open.
   - One-click / voice "camera off" **releases the device** (the existing `cap.release()` is good).
   - The camera is off by default at start-up.
   - Document this in the viva slides.
8. **Security.** Do not let `face_auth` grant admin. 2D webcam face matching is generally spoofable with a photo (general knowledge; not source-checked this session), and AKASHA's admin model is the PBKDF2 password. Gestures must never answer the admin-password step or approve ADMIN-tier actions.
9. **Fix the swipe detector.**
   - Require an open hand and a minimum speed (e.g. over 0.6 frame widths per second), not only a displacement over 8 frames.
   - Ignore the opposite direction for ~0.6 s (the return stroke).
   - Only fire while armed or while a "slides" context is active.

### Gaps
- `face_auth.py`, `gesture_panel.html` and `main.js` were only partly inspected. Whether `gesture_panel.html` forwards anything to the backend was not checked in full.
- CPU use while Whisper, Ollama and gesture all run at once was not measured. It needs a Day-1 measurement on the real PC with a real hand in view.

---

## 5. Evaluation methodology (to make it "a proper project")

### Takeaway
Measure at three levels:
1. **Recogniser:** per-gesture accuracy and a confusion matrix across users and lighting.
2. **System:** gesture-to-action latency, and false activations per hour of normal laptop use.
3. **User:** SUS, Raw NASA-TLX, and task-completion time for voice-only vs voice+gesture, within subjects with counterbalanced order.

This goes beyond the typical MediaPipe virtual-mouse paper, which reports a single accuracy figure without a protocol.

### Cited Findings
- **SUS** (System Usability Scale): created by John Brooke in 1986 as a "quick and dirty" usability scale; the chapter appeared in *Usability Evaluation in Industry* (1996).
  - A score of **68** is the commonly cited average (about the 50th percentile; Sauro 2011). Bangor, Kortum and Miller (2008) found websites averaged 68.
  - Sauro and Lewis proposed a curved grading scale for interpreting scores.

  — [Bentley UX Center](https://www.bentley.edu/centers/user-experience-center/what-every-client-should-know-about-sus-scores); [Wikipedia – SUS](https://en.wikipedia.org/wiki/System_Usability_Scale)
- **NASA-TLX**: Hart and Staveland (1988), "Development of NASA-TLX (Task Load Index)", in *Human Mental Workload* (Hancock and Meshkati, eds.).
  - Six subscales: Mental, Physical and Temporal Demand, Performance, Effort, Frustration.
  - The original weighting uses 15 pairwise comparisons. **Raw TLX** (no weighting) is a common simplification, but raw scores can differ from weighted ones.

  — [Hart & Staveland original (NASA)](https://humansystems.arc.nasa.gov/publications/Hart_Staveland_ORIGINAL_1.pdf); [Wikipedia – NASA-TLX](https://en.wikipedia.org/wiki/NASA-TLX); [Hart 2006 HFES review](https://humansystems.arc.nasa.gov/publications/HFES_2006_Paper.pdf)
- **Arm fatigue**: Consumed Endurance correlates with Borg CR10 perceived exertion, which is a cheap self-report question for a student study — [U. Manitoba](https://hci.cs.umanitoba.ca/publications/details/consumed-endurance-a-metric-to-quantify-arm-fatigue-of-mid-air-interactions)
- **False positives in background activity**: one false positive every 5.1 s per participant for a naive recogniser shows why "false activations during normal use" must be measured — [arXiv 1509.06109](https://arxiv.org/pdf/1509.06109)
- **Subject-independent splits**: HaGRID splits train, validation and test *by subject* (`user_id`), so test users are never seen in training — [HaGRID GitHub](https://github.com/hukenovs/hagrid)
- Meta's sEMG Nature paper reports both offline accuracy on held-out participants and closed-loop performance (gesture detections per second). This is a good model for reporting offline and live numbers separately — [Meta blog](https://www.meta.com/en-gb/blog/reality-labs-surface-emg-research-nature-publication-ar-glasses-orion/); [Nature paper PDF](https://repository.cshl.edu/id/eprint/42049/1/10.1038.s41586-025-09255-w.pdf)
- Typical student papers give accuracy only, without participant or trial counts (e.g. IJRASET 2026) — [IJRASET](https://www.ijraset.com/research-paper/real-time-hand-gesture-recognition-for-markerless-virtual-mouse-control)

### Inferences
A concrete protocol that fits in ~2 days:
1. **Recogniser accuracy (offline + live)**
   - 6–10 participants (classmates, mixed hand sizes and skin tones, glasses and none).
   - 6 gestures + "no gesture" × 10 repetitions × 3 lighting conditions:
     - normal room light;
     - dim (one lamp);
     - backlit (window behind).

     That is ~1,260 trials at 6 participants.
   - Log only landmarks, predicted label, score and timestamps.
   - Report per-gesture precision, recall and F1, a confusion matrix (scikit-learn), and results per lighting condition.
   - Include "no gesture" trials, where the user does natural things (typing, reaching for a cup, scratching their face), to estimate false positives.
2. **Latency**
   - Log `t_capture → t_result (MediaPipe) → t_fire (state machine) → t_action (backend executed)`, using one clock (same machine).
   - Report median and p95 for each stage. Note that dwell time dominates by design (e.g. 400 ms dwell + ~30 ms processing).
   - Optional external check: film the screen and hand with a phone's 240 fps slow-motion mode and count frames.
3. **False activations per hour**
   - Leave gesture mode on for 3 × 20 min of normal work (typing, browsing, a video call), with the camera on and not armed, then armed.
   - Count fired events from the audit log (`source=gesture`). Report FA/hour with and without the clutch. This is a strong slide: "the clutch reduced false activations from X/h to Y/h".
4. **User study (within subjects, counterbalanced)**
   - Tasks:
     - (a) stop a long spoken reply;
     - (b) answer a confirmation ("lock the PC?" → yes);
     - (c) go to the next three PowerPoint slides;
     - (d) "what is this?" about an on-screen item.
   - Each task is done voice-only and voice+gesture, with the order alternated (AB/BA).
   - Measure task time and errors.
   - After each condition: SUS (10 items) and Raw TLX (6 subscales); plus Borg CR10 for arm effort.
   - With 6–10 participants, report descriptive statistics (mean, SD) and, if desired, a Wilcoxon signed-rank test. Avoid overclaiming significance.
5. **Robustness notes**: two hands in view, a person walking behind, a wall-colour background, a long-sleeve cuff, distance 0.5–1.5 m.

### Gaps
- I didn't find a recent (2022–2026) CHI/UIST paper on webcam gestures for desktop assistants to cite as the methodological template. The protocol above combines standard HCI practice with the sources cited.
- Sauro's 2011 primary source and the Bangor et al. 2008 paper weren't fetched directly; they are cited via secondary sources.

---

## 6. Products and wider context (Samsung, Soli, Vision Pro, Ultraleap, Meta EMG, Indian sign-language research)

### Takeaway
Industry history shows that mid-air gestures succeed when they are small, low-effort, confirmable and paired with another modality: Vision Pro's look + pinch, and Meta's wristband pinch. They fail when they are novel, unreliable or costly: Pixel 4 Soli was dropped mainly for cost, regulation and inconsistency, and Galaxy S4 Air Gesture was a gimmick feature. This supports AKASHA's design of a small gesture set that complements voice. Indian sign-language work (AI4Bharat's INCLUDE, iSign) is a credible "future accessibility" direction that uses the same MediaPipe-keypoint pipeline.

### Cited Findings
- **Google Pixel 4 Soli / Motion Sense**: Google dropped the radar and Motion Sense from the Pixel 5.
  - Hardware chief Rick Osterloh cited cost: it would have pushed the price too high.
  - Radar regulations meant Motion Sense never went live outside a few countries.
  - Reviewers called it a battery drain and inconsistent.
  - Google said the technology would return in future.

  — [Tom's Guide](https://www.tomsguide.com/news/google-pixel-5-drops-soli-chip-and-motion-sense-but-the-tech-will-return); [Droid Life](https://www.droid-life.com/2020/10/01/googles-soli-radar-pixel-neural-core-face-unlock-all-cut-from-pixel-5/); [Android Police](https://www.androidpolice.com/2020/10/01/google-says-we-havent-seen-the-last-of-soli-and-motion-sense/); [TechRadar](https://techradar.com/news/google-pixel-5-could-dump-the-pixel-4s-most-unpopular-feature)
- **Samsung Galaxy S4 Air Gesture (2013)**: wave to answer calls, swipe to scroll, using a sensor at the top right above the screen. Reviews ranged from "works surprisingly well" (Stuff) to "less innovative than it seemed" (Phys.org) — [TechCrunch](https://techcrunch.com/2013/04/23/samsung-galaxy-s4-review-the-s-stands-for-super-not-simple); [Samsung support](https://www.samsung.com/hk_en/support/mobile-devices/what-is-air-gesture-and-when-i-use-air-gesture-menu/); [GSMArena](https://www.gsmarena.com/samsung_galaxy_s4-review-914p5.php)
- **Apple Vision Pro**: look plus a thumb-index tap selects, and gestures work with the hands resting in the lap ("indirect gestures") — [Apple Support](https://support.apple.com/en-asia/117741); [Apple HIG](https://developer.apple.com/design/human-interface-guidelines/designing-for-visionos)
- **Ultraleap (Leap Motion)**:
  - Leap Motion Controller 2 launched in 2023 at $140 (pre-order); the company said it had sold more than 1 million Leap Motion trackers — [PR Newswire](https://prnewswire.com/news-releases/ultraleap-launches-second-generation-of-iconic-hand-tracking-camera--leap-motion-controller-2-301838782.html)
  - Hyperion tracking software launched in May 2024 — [UploadVR](https://www.uploadvr.com/ultraleap-hyperion-hand-tracking/)
  - In June 2024 Ultraleap was reported to be restructuring, laying off staff and selling its hand-tracking technology — [PhoneArena](https://www.phonearena.com/news/ultraleap-laying-off-staff-selling-hand-tracking-technology_id159967)
- **Meta sEMG wristband ("Meta Neural Band")**:
  - Paper: Kaifosh, Reardon et al. (Reality Labs), "A generic non-invasive neuromotor interface for human-computer interaction", *Nature* 645 (2025).
  - Over 90% offline classification accuracy for held-out participants on handwriting and gesture tasks, with no per-user calibration.
  - Closed-loop: a median of 0.88 gesture detections per second on a discrete-gesture task, and 20.9 words/min handwriting.
  - Personalisation improved handwriting decoding by 16%.
  - Participant counts ranged from 162 to 6,627 depending on the task.

  — [Nature paper PDF (CSHL repository)](https://repository.cshl.edu/id/eprint/42049/1/10.1038.s41586-025-09255-w.pdf); [Meta blog](https://www.meta.com/en-gb/blog/reality-labs-surface-emg-research-nature-publication-ar-glasses-orion/); [IEEE Spectrum](https://spectrum.ieee.org/meta-wristband-interface)
- The device is shown under the name "Meta Neural Band" in NeurIPS demo listings — [NeurIPS 2026 demo](https://neurips.cc/virtual/2026/174097)
- **INCLUDE (AI4Bharat, IIT Madras)**:
  - An Indian Sign Language dataset of 4,287 videos (4,292 after later additions), 263 word signs in 15 categories, about 0.27 M frames.
  - Signed by deaf students of St. Louis School for the Deaf, Adyar, Chennai.
  - The best model reaches 94.5% on INCLUDE-50 and 85.6% on the full INCLUDE.

  — [Zenodo record](https://zenodo.org/records/4010759)
- The INCLUDE training code uses **MediaPipe keypoints + a transformer** — [AI4Bharat INCLUDE GitHub](https://github.com/AI4Bharat/INCLUDE). The accuracy of that code path was not confirmed.
- **iSign**, a benchmark for Indian Sign Language processing (ACL Findings 2024) — [arXiv 2407.05404](https://arxiv.org/html/2407.05404); [ACL Anthology](https://aclanthology.org/2024.findings-acl.643.pdf)

### Inferences
- **Pitch framing:**
  - "Gesture as a *complement* to voice, not a replacement": the Vision Pro and Meta wristband pattern of small, low-effort, confirmable inputs.
  - "Avoiding Soli's mistakes": no special hardware (an existing webcam), local and free, a small vocabulary, measured reliability.
- **India angle:**
  - The same MediaPipe-landmark pipeline is what INCLUDE's code uses.
  - Future work: recognise a handful of ISL signs (e.g. "yes", "no", "help", "thank you") as commands for deaf or hard-of-hearing users who can't use a voice assistant.
  - Cite INCLUDE and iSign.
- Meta's results show that **generic models without per-user calibration** need data from thousands of people. AKASHA's equivalent is relying on Google's pretrained canned gestures rather than training its own on ~6 classmates.

### Gaps
- No 2025–2026 information was found on Ultraleap's status after the June 2024 restructuring, or on who bought the hand-tracking business.
- The Meta Neural Band's commercial launch details (product pairing, price, date) were not verified this session.
- Whether the Galaxy S4's Air Gesture sensor is infrared was not confirmed by the sources retrieved.
- No Indian research specifically on *gesture control of desktop assistants* beyond low-tier journal papers (IJRASET, IJARST, IRJET) was found.

---

## 7. Practical 6-day build-and-evaluate blueprint (Tue 8 Dec → Mon 14 Dec 2026)

### Takeaway
The plan is realistic because the hard parts already run on this PC:
- MediaPipe Tasks 1.0.1;
- the `.task` model;
- the camera thread;
- the WebSocket and the Electron spawn.

The work is (1) a proper gesture state machine (clutch, dwell, hysteresis, cooldown), (2) routing gestures through AKASHA's pipeline, policy and audit instead of `pyautogui`, (3) the 4–6 high-value voice-linked gestures, (4) UI indicator and preview in `index.html`, and (5) two days of measurement.

### Cited Findings
- Installed and working: mediapipe 1.0.1 (Tasks API), opencv-python 5.0.0.93, Python 3.11.9, and `akasha_core/gesture/gesture_recognizer.task`. Benchmark: ~7.7 ms/frame with no hand in view — local checks this session
- The current module's problems (direct `pyautogui`, 165 ms hold, no cooldown or arming, odd mapping, not connected to `index.html`) — [gesture_server.py](C:/Users/Admin/Documents/AKASHA_Repo/akasha_core/gesture/gesture_server.py); [index.html](C:/Users/Admin/Documents/AKASHA_Repo/akasha_electron/ui/index.html)
- The legacy `mp.solutions` API is absent, so Tasks API code must be used (tutorials based on `mp.solutions` won't run) — local check; [MediaPipe Solutions guide](https://developers.google.com/edge/mediapipe/solutions/guide)
- Model Maker supports only Python ≤3.10 and was last released in Apr 2024. Avoid it on the critical path — [PyPI – mediapipe-model-maker](https://pypi.org/project/mediapipe-model-maker/)

### Inferences
Day-by-day plan (inference; adjust to team size of ~3–4):

| Day | Goal | Concrete tasks | Done when |
|---|---|---|---|
| **Tue 8 Dec (today, ½ day)** | Decide and baseline | Agree on the vocabulary (Key question 3 table); pin `mediapipe==1.0.1`; measure per-frame latency **with a hand** on the real webcam; note FPS and CPU % while Whisper and Ollama are idle or busy | Numbers in a notes file; vocabulary frozen |
| **Wed 9 Dec** | Core engine | Refactor `gesture_server.py`: real monotonic timestamps; `GestureStateMachine` (arming, dwell, hysteresis 0.7/0.5, cooldown, release-before-refire); swipe with velocity + return-stroke block; remove `pyautogui`; send events with `POST /gesture` to the backend; landmark-only JSON log for evaluation; unit tests that replay recorded landmark sequences (offline, like the existing FakeLLM tests) | Tests pass; events reach the backend |
| **Thu 10 Dec** | Voice integration | Backend `/gesture` → pipeline: Open_Palm → stop TTS / stop listening; Thumb_Up/Down → pending yes/no (CONFIRM tier only, never the admin step); ILoveYou → wake (same as the wake word); audit log `source=gesture`; "What AKASHA did" shows gesture actions | Live demo: "lock my PC?" → 👍 → locks; long reply → ✋ → silence |
| **Fri 11 Dec** | UI + showpiece | `index.html`: camera on/off switch (off at start-up), red "camera on" dot, a mini canvas drawing the 21 landmarks (no video sent), gesture state chip; next/previous slide by swipe (armed); **deictic "what is this?"** (fingertip → cursor; crop screenshot around the cursor → vision tool); optional pinch-click | All demo gestures work from the main UI |
| **Sat 12 Dec** | Evaluation, part 1 | Accuracy session (6+ classmates × 7 classes × 10 reps × 3 lighting conditions), landmarks only; confusion-matrix script (scikit-learn); latency breakdown; 60 min false-activation run (with vs without clutch) | Confusion matrix, latency table and FA/hour computed |
| **Sun 13 Dec** | Evaluation, part 2 + slides | User study (voice-only vs voice+gesture, counterbalanced): task times, SUS, Raw TLX, Borg CR10; slides: related work (Bolt, Jacob, Hincapié-Ramos, Wachs, MediaPipe Hands, HaGRID, Jester), architecture diagram, results, privacy, limitations, future work (ISL via INCLUDE) | Results slides ready; code frozen by evening |
| **Mon 14 Dec** | Showcase | Morning rehearsal in the demo room's lighting; fallback: if the camera fails, voice still works (the gesture process is separate); camera off by default | Demo |

Demo script (suggested order, ~2 min):
1. Ask a question and start a long reply, then raise ✋ → AKASHA stops talking.
2. "Lock my PC" → AKASHA asks for confirmation → 👍 → done. Show the audit and live panel entry "source: gesture, risk: confirm".
3. Show 🤟 → AKASHA starts listening without the wake word.
4. Open the slides → swipe → next slide.
5. Point at an on-screen image and say "what is this?" → the vision model describes the region (Put-That-There moment).
6. Show the live confusion matrix / FA-per-hour slide.

Risks and mitigations:
- **Lighting at the venue.** Test at the venue if possible; keep "dim/backlit" results honest in the slides.
- **Thumb_Up confused with other poses.** Use a longer dwell for yes/no (~0.5–0.6 s) and only accept it while a prompt is pending.
- **Two hands or bystanders.** `num_hands=1` and the largest/closest hand.
- **Camera already in use** (Teams or Zoom). Show a clear UI error; the existing probe loop handles indices 0–3.
- **Thermal/CPU contention with Whisper.** Lower the FPS while transcribing.

### Gaps
- The real per-frame cost **with a hand in view**, and the CPU load alongside Whisper and Ollama on this laptop, are unmeasured until Day 1.
- The existing `face_auth.py` behaviour and its effect on CPU (every 5th frame) were not benchmarked.
- Whether TTS barge-in can be triggered from an external event without touching Akashvani internals depends on `voice/assistant.py` and `voice/tts.py`, which this research did not inspect.
