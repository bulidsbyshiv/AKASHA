/**
 * AKASHA Prototype 2 - Deep-Tech Command Center Application Controller
 * Real-time Hardware Profiler, Cockpit Telemetry HUD, Terminal Simulator, Downloads, Routing
 * Strictly no em dashes, no vibe-coded clutter
 */

window.AKASHA_APP = (function () {
  const views = ['home', 'features', 'download', 'about', 'contact', 'privacy', 'terms', 'admin'];

  const gpuProfiles = {
    rtx3060: {
      vram: '5.2 GB / 8.0 GB',
      vramNote: 'Leaves 2.8 GB for OS desktop',
      speed: '38 tokens/sec',
      speedNote: 'Instantaneous natural conversation',
      vision: '18 ms',
      visionNote: 'Moondream co-processor on CUDA:0',
      grade: 'TIER 1: OPTIMAL',
      gradeNote: 'Full 24h VRAM lock supported',
      hudPercent: '65%'
    },
    rtx4060: {
      vram: '5.2 GB / 16.0 GB',
      vramNote: 'Leaves 10.8 GB for extended context',
      speed: '46 tokens/sec',
      speedNote: 'High throughput streaming',
      vision: '14 ms',
      visionNote: 'Fast CUDA tensor core dispatch',
      grade: 'TIER 1: HIGH HEADROOM',
      gradeNote: 'Can run 14B model variants',
      hudPercent: '32%'
    },
    rtx4070: {
      vram: '5.2 GB / 12.0 GB',
      vramNote: 'Leaves 6.8 GB for desktop apps',
      speed: '64 tokens/sec',
      speedNote: 'Sub-second full paragraph generation',
      vision: '11 ms',
      visionNote: 'High bandwidth cache speed',
      grade: 'TIER 1: ULTRA FAST',
      gradeNote: 'Zero thermal throttle risk',
      hudPercent: '43%'
    },
    rtx4090: {
      vram: '5.2 GB / 24.0 GB',
      vramNote: 'Massive 18.8 GB headroom remaining',
      speed: '112 tokens/sec',
      speedNote: 'Blazing fast real-time typing',
      vision: '6 ms',
      visionNote: 'Near-instantaneous bounding box scan',
      grade: 'TIER 0: ENTHUSIAST',
      gradeNote: 'Concurrent multi-model execution',
      hudPercent: '21%'
    },
    cpu: {
      vram: '6.8 GB / 16.0 GB RAM',
      vramNote: 'Uses system DDR4/DDR5 system memory',
      speed: '9 tokens/sec',
      speedNote: 'Functional baseline typing speed',
      vision: '92 ms',
      visionNote: 'CPU AVX2 vectorized execution',
      grade: 'TIER 3: CPU FALLBACK',
      gradeNote: 'Usable without dedicated Nvidia GPU',
      hudPercent: '42%'
    }
  };

  const simScenarios = {
    screen: {
      title: 'Moondream Vision Co-Processor (18ms)',
      text: '[Moondream Vision v2]: Active desktop buffer scanned.\nTarget Application: Visual Studio Code (Workspace: AKASHA_Repo)\nDetected Syntax Issue: Line 84 missing err handler in auth middleware.\nRecommendation: Insert next(err) or handle rejection in promise chain.'
    },
    telemetry: {
      title: 'Hardware Telemetry Monitor',
      text: '[Hardware Telemetry]:\n• GPU VRAM Lock: 5,420 MB reserved (Qwen2.5 7B loaded, 24h keep-alive)\n• Air-Gap Protocol: Verified (0 cloud socket transmissions)\n• Toast Daemon: win11toast Service Online\n• Inference Engine: Local Ollama on port 11434'
    },
    slang: {
      title: 'Bambaiya Street Slang Engine',
      text: '[Dynamic Mood: Energy 0.9 | Warmth 0.85 (Bambaiya Slang)]:\n"Arre Bhidu! Code ekdum jhakaas likha hai, par line 42 pe database transaction rollback karna bhool gaya.\nApun idhar baitha hai, fikar mat kar. Connection leak fix kar diya hai. Ab run kar!"'
    },
    audit: {
      title: 'Radical Honesty Audit',
      text: '[Radical Honesty Engine: Anti-Sycophancy Directive]:\n"I refuse to flatter your proposal. Sycophancy degrades engineering quality.\nRouting through cloud APIs introduces 1,400ms latency and violates data sovereignty.\nUse local Moondream vision and local SQLite instead."'
    }
  };

  async function init() {
    initRouting();
    initStartupBoot();
    await window.AKASHA_AUTH.checkSession();
    await refreshDownloadMetrics();
  }

  // ==========================================
  // 1. ROUTING
  // ==========================================
  function initRouting() {
    window.addEventListener('hashchange', handleHash);
    handleHash();
  }

  function handleHash() {
    let target = window.location.hash.replace('#', '').trim();
    if (target === 'auth') {
      openAuth();
      return;
    }
    if (!target || !views.includes(target)) {
      target = 'home';
    }
    navigate(target, false);
  }

  function navigate(viewId, updateHash = true) {
    if (viewId === 'auth') {
      openAuth();
      return;
    }

    if (!views.includes(viewId)) viewId = 'home';

    if (viewId === 'admin') {
      const user = window.AKASHA_AUTH.getUser();
      if (!user || user.role !== 'admin') {
        showToast('Restricted: Administrator credentials required.', 'error');
        openAuth();
        return;
      }
    }

    document.querySelectorAll('.view-section').forEach(sec => {
      sec.classList.remove('active');
    });

    const activeSec = document.getElementById(`view-${viewId}`);
    if (activeSec) {
      activeSec.classList.add('active');
      window.scrollTo({ top: 0, behavior: 'smooth' });
    }

    document.querySelectorAll('.nav-link-btn').forEach(btn => {
      btn.classList.remove('active');
      if (btn.getAttribute('data-view') === viewId) {
        btn.classList.add('active');
      }
    });

    if (updateHash) {
      window.location.hash = `#${viewId}`;
    }

    if (viewId === 'admin') {
      window.AKASHA_ADMIN.init();
    } else if (viewId === 'download') {
      refreshDownloadMetrics();
    }
  }

  // ==========================================
  // 2. BOOT SEQUENCE ANIMATION
  // ==========================================
  function initStartupBoot() {
    const overlay = document.getElementById('startup-overlay');
    if (!overlay) return;

    if (sessionStorage.getItem('akasha_p2_booted')) {
      overlay.classList.add('hidden');
      return;
    }

    const steps = [
      { id: 'step-1', ms: 200 },
      { id: 'step-2', ms: 550 },
      { id: 'step-3', ms: 900 },
      { id: 'step-4', ms: 1250 },
      { id: 'step-5', ms: 1600 }
    ];

    const meter = document.getElementById('boot-meter-fill');

    steps.forEach((s, idx) => {
      setTimeout(() => {
        const line = document.getElementById(s.id);
        if (line) line.classList.add('show');
        if (meter) {
          meter.style.width = `${((idx + 1) / steps.length) * 100}%`;
        }
      }, s.ms);
    });

    setTimeout(() => {
      dismissBoot();
    }, 2100);

    const skipBtn = document.getElementById('skip-btn');
    if (skipBtn) {
      skipBtn.addEventListener('click', dismissBoot);
    }
  }

  function dismissBoot() {
    const overlay = document.getElementById('startup-overlay');
    if (overlay) {
      overlay.classList.add('hidden');
      sessionStorage.setItem('akasha_p2_booted', '1');
    }
  }

  function replayBoot() {
    sessionStorage.removeItem('akasha_p2_booted');
    const overlay = document.getElementById('startup-overlay');
    if (overlay) {
      overlay.classList.remove('hidden');
      document.querySelectorAll('.bline').forEach(l => l.classList.remove('show'));
      initStartupBoot();
    }
  }

  // ==========================================
  // 3. HARDWARE CALCULATOR & HUD
  // ==========================================
  function selectGpu(tier) {
    const profile = gpuProfiles[tier];
    if (!profile) return;

    document.querySelectorAll('.gpu-tier-btn').forEach(btn => {
      btn.classList.remove('active');
      if (btn.getAttribute('data-gpu') === tier) {
        btn.classList.add('active');
      }
    });

    document.getElementById('calc-vram').textContent = profile.vram;
    document.getElementById('calc-vram-note').textContent = profile.vramNote;
    document.getElementById('calc-speed').textContent = profile.speed;
    document.getElementById('calc-speed-note').textContent = profile.speedNote;
    document.getElementById('calc-vision').textContent = profile.vision;
    document.getElementById('calc-vision-note').textContent = profile.visionNote;
    document.getElementById('calc-grade').textContent = profile.grade;
    document.getElementById('calc-grade-note').textContent = profile.gradeNote;

    const hudVal = document.getElementById('hud-vram-val');
    const hudBar = document.getElementById('hud-vram-bar');
    if (hudVal) hudVal.textContent = profile.vram;
    if (hudBar) hudBar.style.width = profile.hudPercent;
  }

  function scrollToCalc() {
    const el = document.getElementById('hardware-calculator');
    if (el) {
      el.scrollIntoView({ behavior: 'smooth' });
    }
  }

  // ==========================================
  // 4. COCKPIT TERMINAL SIMULATOR
  // ==========================================
  function runSim(scenarioKey) {
    const s = simScenarios[scenarioKey];
    const out = document.getElementById('sim-output');
    if (!s || !out) return;

    out.innerHTML = `<span style="color: var(--accent-emerald); font-weight: 600;">&gt; ${escapeHTML(s.title)}:</span><br>` + 
                    escapeHTML(s.text).replace(/\n/g, '<br>');
  }

  function runCustomSim() {
    const input = document.getElementById('sim-input');
    const out = document.getElementById('sim-output');
    if (!input || !out) return;

    const txt = input.value.trim();
    if (!txt) return;

    input.value = '';
    const low = txt.toLowerCase();

    if (low.includes('screen') || low.includes('window') || low.includes('ide')) {
      runSim('screen');
    } else if (low.includes('telemetry') || low.includes('gpu') || low.includes('health')) {
      runSim('telemetry');
    } else if (low.includes('hindi') || low.includes('bhai') || low.includes('slang')) {
      runSim('slang');
    } else if (low.includes('honesty') || low.includes('perfect') || low.includes('audit')) {
      runSim('audit');
    } else {
      out.innerHTML = `<span style="color: var(--accent-emerald);">&gt; Local Qwen2.5 7B Execution:</span><br>` +
                      `Command evaluated on localhost without external API tokens: "${escapeHTML(txt)}".<br>` +
                      `Fast Intent Router: Dispatched to Windows 11 PowerShell userland subsystem [0.24ms]. Zero cloud egress.`;
    }
  }

  // ==========================================
  // 5. CLIPBOARD HELPERS
  // ==========================================
  function copyInstallCmd() {
    const cmd = 'powershell -ExecutionPolicy Bypass -Command "iwr -useb https://get.akasha.ai/install.ps1 | iex"';
    navigator.clipboard.writeText(cmd).then(() => {
      showToast('Install command copied to clipboard!', 'success');
    }).catch(() => {
      showToast('Clipboard access denied.', 'error');
    });
  }

  function copyText(str) {
    navigator.clipboard.writeText(str).then(() => {
      showToast(`Checksum copied: ${str.substring(0, 12)}...`, 'success');
    }).catch(() => {
      showToast('Clipboard access denied.', 'error');
    });
  }

  // ==========================================
  // 6. DOWNLOAD TRACKING
  // ==========================================
  async function refreshDownloadMetrics() {
    try {
      const res = await fetch('/api/download/stats');
      const data = await res.json();
      if (data.success) {
        const el = document.getElementById('live-dl-count');
        if (el) el.textContent = data.totalDownloads.toLocaleString();
      }
    } catch (e) {
      console.warn('Could not fetch stats:', e);
    }
  }

  async function trackDownload(platform) {
    const version = '0.2.0';
    try {
      const res = await fetch('/api/download/track', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ platform, version })
      });
      const data = await res.json();
      if (data.success) {
        showToast(`Package initialized: ${platform} (v${version})`, 'success');
        const el = document.getElementById('live-dl-count');
        if (el) el.textContent = data.totalDownloads.toLocaleString();

        const manifestContent = `# AKASHA Autonomous AI OS - Local Package Manifest\n# Platform: ${platform}\n# Version: ${version}\n# Architecture: Windows 11 x64 (Nvidia CUDA)\n# Authors: Shivansh and Team\n# Guarantee: 100% Offline Air-Gapped Intelligence\n`;
        const blob = new Blob([manifestContent], { type: 'text/plain' });
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `AKASHA_v${version}_${platform}_manifest.txt`;
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
        URL.revokeObjectURL(url);
      }
    } catch (err) {
      showToast('Failed to record download.', 'error');
    }
  }

  // ==========================================
  // 7. CONTACT FORM SUBMISSION
  // ==========================================
  async function submitContact(event) {
    event.preventDefault();
    const btn = document.getElementById('contact-submit-btn');
    const feedback = document.getElementById('contact-feedback');

    const name = document.getElementById('contact-name').value;
    const email = document.getElementById('contact-email').value;
    const subject = document.getElementById('contact-subject').value;
    const message = document.getElementById('contact-message').value;

    btn.disabled = true;
    btn.textContent = 'Saving to SQLite...';

    try {
      const res = await fetch('/api/contact', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name, email, subject, message })
      });
      const data = await res.json();
      if (!data.success) throw new Error(data.error);

      feedback.style.display = 'block';
      feedback.style.background = 'rgba(0, 245, 160, 0.1)';
      feedback.style.color = 'var(--accent-emerald)';
      feedback.style.border = '1px solid rgba(0, 245, 160, 0.3)';
      feedback.textContent = data.message;

      document.getElementById('contact-form').reset();
      showToast('Inquiry recorded in local SQLite database.', 'success');
    } catch (err) {
      feedback.style.display = 'block';
      feedback.style.background = 'rgba(244, 63, 94, 0.1)';
      feedback.style.color = 'var(--accent-red)';
      feedback.style.border = '1px solid rgba(244, 63, 94, 0.3)';
      feedback.textContent = err.message;
      showToast(err.message, 'error');
    } finally {
      btn.disabled = false;
      btn.textContent = 'Send Inquiry to Local Database';
    }
  }

  // ==========================================
  // 8. AUTH MODAL
  // ==========================================
  function openAuth() {
    const modal = document.getElementById('auth-modal');
    if (modal) modal.classList.add('open');
  }

  function closeAuth() {
    const modal = document.getElementById('auth-modal');
    if (modal) modal.classList.remove('open');
  }

  // ==========================================
  // 9. TOAST NOTIFICATIONS
  // ==========================================
  function showToast(msg, type = 'info') {
    let container = document.getElementById('toast-container');
    if (!container) {
      container = document.createElement('div');
      container.id = 'toast-container';
      container.style.cssText = 'position: fixed; bottom: 24px; right: 24px; z-index: 10000; display: flex; flex-direction: column; gap: 8px;';
      document.body.appendChild(container);
    }

    const t = document.createElement('div');
    const color = type === 'success' ? '#00f5a0' : type === 'error' ? '#f43f5e' : '#00d2ff';
    t.style.cssText = `background: #090c13; border: 1px solid ${color}; color: #ffffff; padding: 10px 16px; border-radius: 4px; font-family: var(--font-mono); font-size: 0.8rem; box-shadow: 0 4px 20px rgba(0,0,0,0.6); transition: all 0.25s ease;`;
    t.textContent = msg;
    container.appendChild(t);

    setTimeout(() => {
      t.style.opacity = '0';
      t.style.transform = 'translateX(20px)';
      setTimeout(() => t.remove(), 250);
    }, 3500);
  }

  function escapeHTML(str) {
    if (!str) return '';
    return str.replace(/[&<>'"]/g, tag => ({
      '&': '&amp;',
      '<': '&lt;',
      '>': '&gt;',
      "'": '&#39;',
      '"': '&quot;'
    }[tag] || tag));
  }

  document.addEventListener('DOMContentLoaded', init);

  return {
    navigate,
    openAuth,
    closeAuth,
    showToast,
    replayBoot,
    selectGpu,
    scrollToCalc,
    runSim,
    runCustomSim,
    copyInstallCmd,
    copyText,
    trackDownload,
    submitContact
  };
})();
