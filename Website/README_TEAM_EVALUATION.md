# AKASHA Startup Web Portal Prototypes - Team Handover & Evaluation

This directory contains two distinctly architected startup website prototypes for the **AKASHA (आकाश)** Offline Autonomous AI OS final year capstone project.

---

## 1. Quick Launch (For Teammates)

To run both websites simultaneously on your machine, simply double-click:
* **`start_both_prototypes.bat`** (Launches Prototype 1 on port 3000 and Prototype 2 on port 3001, installing dependencies automatically if needed).

Or launch individually:
* **`start_prototype_1.bat`** -> [http://localhost:3000](http://localhost:3000)
* **`start_prototype_2.bat`** -> [http://localhost:3001](http://localhost:3001)

---

## 2. Shared Network Access (College Wi-Fi / LAN)

If Shivansh is currently running the servers on his computer, you can view them directly on your phone or laptop connected to the same network:
* **Prototype 1**: `http://10.245.33.53:3000`
* **Prototype 2**: `http://10.245.33.53:3001`

---

## 3. Evaluation Comparison Matrix

| Feature | Prototype 1 (Port 3000) | Prototype 2 (Port 3001) |
| :--- | :--- | :--- |
| **Design Language** | Cyberpunk Glassmorphism Studio | Deep-Tech Command Center & Mission Control (Linear / Raycast vibe) |
| **Top Navbar** | Floating rounded capsule with amber badge | Edge-to-edge full-width fixed header with live local host status |
| **Canvas Animation** | Floating neural constellation particles | Tactical Vector Radar Sweep + Dynamic interactive audio/neural oscilloscope |
| **Hero Layout** | Centered single-column hero + terminal box | Asymmetric Two-Column Cockpit (Left: Editorial & 1-click install pill; Right: Live Compute HUD) |
| **Hardware Compatibility** | Static specification metrics | Interactive GPU Calculator (Click between RTX 3060, 4070, 4090, CPU to see live VRAM footprint & speed) |
| **Features Layout** | Multi-column grid cards | Interactive Modern Bento Grid with live 0ms regex routing & Moondream window detection |
| **Color Identity** | Neon amber and glowing obsidian | Stealth Matte Carbon (`#07090e`) + Laser Emerald (`#00f5a0`) + Radar Cyan (`#00d2ff`) |
| **Database Engine** | SQLite in WAL mode (`node:sqlite`) | SQLite in WAL mode (`node:sqlite`) |
| **Security & Auth** | JWT HttpOnly cookie + bcrypt hashing | Split-Deck Cybernetic Auth with cryptographic audit stream |

---

## 4. Sign-in Credentials

Passwords are **not** stored in the source code. Each prototype reads them from a private `.env` file:
* **Administrator**: `admin@akasha.local` (role `admin`: user manager, download tracker, inquiry inbox)
* **Standard User**: `shivansh@akasha.local` (role `user`)

To choose the passwords, copy `.env.example` to `.env` in the prototype folder and fill in
`ADMIN_PASSWORD` and `DEMO_USER_PASSWORD` (and optionally `JWT_SECRET`). If you leave them empty,
random passwords are generated on the first start, printed in the console and saved in
`data/initial_credentials.txt`. Setting a password in `.env` later also updates an existing database.
`.env` and `data/` are git-ignored, so never commit them.

*(The "Fill Admin" / "Fill User" buttons in the login modal fill in the email only.)*

---

## 5. Architectural Guarantees & Constraints
- **Zero Cloud Leaks**: Built specifically to showcase the 100% offline, air-gapped capabilities of AKASHA.
- **No Em Dashes**: Clean, precise typography with zero forbidden character artifacts.
- **No AI Slop Copy**: Grounded strictly in authentic Windows 11 desktop automation (Qwen2.5 7B, Moondream v2 vision co-processor, PyAutoGUI, PowerShell 7.4).
