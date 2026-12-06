# AKASHA (आकाश) — Web Portal & Startup Platform (Prototype 1)

**Autonomous AI OS Personal Assistant Official Web Portal**
Created for college final year project & startup launch by **Shivansh & Team**.

---

## Key Features Built & Implemented

1. **Brand Identity & Aesthetic**:
   - Modern Obsidian & Cyberpunk glassmorphic dark theme (`Outfit`, `Inter`, `JetBrains Mono` fonts).
   - High-contrast signature neon amber/orange accents matching the technical catalog.
   - Interactive 60fps Neural Constellation HTML5 Canvas background with dynamic particle physics and mouse repulsion.
   - High-tech startup boot animation sequence on initial load with terminal logs and skip trigger.
   - **Zero "Vibe-Coded" Clutter**: No cheap templates or messy spacing.
   - **Zero Emoji Icons**: Replaced with handcrafted, high-precision SVG icons across the entire site.
   - **Zero "Made with AI" tags**: Pure, sovereign startup branding.
   - **Zero AI-slop copy**: Authentic, engineer-grade copy reflecting AKASHA's real features from `AKASHA_Feature_Catalog.html`.

2. **Complete Page Suite**:
   - **Home Page**: Hero with live telemetry bar, Interactive Agent Terminal Simulator (with Moondream vision audit, hardware telemetry, Bambaiya street slang mode, and radical honesty test), 5 Core Architecture Pillars, Privacy & Benchmark Matrix vs Cloud AI, and Hardware Requirements.
   - **Features & Architecture**: Complete technical catalog with exact source paths (`honesty_layer.py`, `mood_vector.py`, `emotion_detector.py`, PyMuPDF, etc.).
   - **Download Hub**: Windows 11 Desktop Installer (.exe), Portable Developer Archive (.zip), and Quantized Model Weights Bundle (GGUF), with SHA-256 checksums and real-time live download tracking.
   - **About Us**: The Sovereign AI Manifesto, origin story, Shivansh & Team credentials, and why radical honesty matters.
   - **Contact Us**: Working contact form saving to SQLite with real-time feedback and direct developer channels.
   - **Privacy Policy**: 100% offline air-gap charter, zero third-party telemetry, local file paths disclosure (`data/user_profile.json`, `akasha_chats.json`).
   - **Terms & Conditions**: Sovereign desktop execution guidelines, local execution responsibility, and admin security gate protocols.
   - **Animated Auth Page**: Sleek sign-in / registration toggle, real-time validation, password encryption with bcrypt, and Quick Demo credentials fill buttons.
   - **Admin Management Panel**:
     - Live KPI cards: Total registered users, total downloads, unread contact inquiries, workstation telemetry.
     - User Management: View all users, search/filter, toggle Active/Suspended, promote/demote Admin role, and delete users.
     - Contact Inquiries Inbox: Read messages, mark Reviewed/Resolved, delete.
     - Security Audit Log Feed: Complete immutable trail of system logins, registrations, and administrative changes.

3. **Backend & Database Engine**:
   - **Runtime**: Node.js v24 + Express.
   - **Database**: Built-in `node:sqlite` (zero native compilation issues, WAL mode enabled, high performance).
   - **Security**:
     - `bcryptjs` password hashing with salt.
     - JWT tokens in secure HTTP-only cookies and bearer headers.
     - Role-Based Access Control (`admin` vs `user`).
     - Strict rate limiting on auth and contact endpoints (`express-rate-limit`).
     - `helmet` with custom Content Security Policy (CSP).

---

## Quick Start & Running

### 1. Launch Server
From `C:\Users\Admin\Documents\AKASHA_Repo\Website\prototype_1`:
```powershell
npm start
```

For live reload development:
```powershell
npm run dev
```

### 2. Access Portal in Browser
Open: [http://localhost:3000](http://localhost:3000)

### 3. Credentials
- **Super Administrator**: `admin@akasha.local`
- **Demo User**: `shivansh@akasha.local`

Passwords are not in the source code. Copy `.env.example` to `.env` and set `ADMIN_PASSWORD`,
`DEMO_USER_PASSWORD` and `JWT_SECRET`. Anything left empty is generated on the first start and the
passwords are saved in `data/initial_credentials.txt`. `.env` and `data/` are git-ignored.
*(The quick-fill buttons on the Sign In page fill in the email only.)*
