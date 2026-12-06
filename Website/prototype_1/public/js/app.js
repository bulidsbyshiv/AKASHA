/**
 * AKASHA Web Portal Main Application Controller
 * Routing, Interactive Terminal, Boot Sequence, Telemetry & Download Tracker
 */

window.AKASHA_APP = (function () {
  const routes = ['home', 'features', 'download', 'about', 'contact', 'privacy', 'terms', 'auth', 'admin'];

  // Initialize
  async function init() {
    initRouting();
    initBootSequence();
    initTerminalSimulator();
    initContactForm();
    initDownloadCards();
    await window.AKASHA_AUTH.checkSession();
    await fetchLiveStats();
  }

  // ==========================================
  // 1. ROUTING & NAVIGATION
  // ==========================================
  function initRouting() {
    window.addEventListener('hashchange', handleHashChange);
    handleHashChange();
  }

  function handleHashChange() {
    let hash = window.location.hash.replace('#', '').trim();
    if (!hash || !routes.includes(hash)) {
      hash = 'home';
    }
    navigate(hash, false);
  }

  function navigate(viewName, updateHash = true) {
    if (!routes.includes(viewName)) viewName = 'home';

    if (viewName === 'admin') {
      const user = window.AKASHA_AUTH.getUser();
      if (!user || user.role !== 'admin') {
        showToast('Administrator access restricted. Please sign in as admin.', 'error');
        navigate('auth', updateHash);
        return;
      }
    }

    // Toggle active classes on sections
    document.querySelectorAll('.view-section').forEach(sec => {
      sec.classList.remove('active');
    });

    const targetSec = document.getElementById(`view-${viewName}`);
    if (targetSec) {
      targetSec.classList.add('active');
      window.scrollTo({ top: 0, behavior: 'smooth' });
    }

    // Update nav links
    document.querySelectorAll('.nav-link').forEach(link => {
      link.classList.remove('active');
      if (link.getAttribute('data-view') === viewName) {
        link.classList.add('active');
      }
    });

    if (updateHash) {
      window.location.hash = `#${viewName}`;
    }

    // Trigger view-specific loaders
    if (viewName === 'admin') {
      window.AKASHA_ADMIN.init();
    } else if (viewName === 'download') {
      fetchLiveStats();
    }
  }

  // ==========================================
  // 2. STARTUP BOOT SEQUENCE ANIMATION
  // ==========================================
  function initBootSequence() {
    const overlay = document.getElementById('startup-overlay');
    if (!overlay) return;

    const hasBooted = sessionStorage.getItem('akasha_booted_session');
    if (hasBooted) {
      overlay.classList.add('hidden');
      return;
    }

    const lines = [
      { id: 'bline-1', delay: 250 },
      { id: 'bline-2', delay: 650 },
      { id: 'bline-3', delay: 1050 },
      { id: 'bline-4', delay: 1450 },
      { id: 'bline-5', delay: 1850 }
    ];

    const progressBar = document.getElementById('boot-progress-fill');

    lines.forEach((item, index) => {
      setTimeout(() => {
        const el = document.getElementById(item.id);
        if (el) el.classList.add('visible');
        if (progressBar) {
          progressBar.style.width = `${((index + 1) / lines.length) * 100}%`;
        }
      }, item.delay);
    });

    setTimeout(() => {
      finishBoot();
    }, 2400);

    const skipBtn = document.getElementById('skip-boot-btn');
    if (skipBtn) {
      skipBtn.addEventListener('click', finishBoot);
    }
  }

  function finishBoot() {
    const overlay = document.getElementById('startup-overlay');
    if (overlay) {
      overlay.classList.add('hidden');
      sessionStorage.setItem('akasha_booted_session', '1');
    }
  }

  function retriggerBoot() {
    sessionStorage.removeItem('akasha_booted_session');
    const overlay = document.getElementById('startup-overlay');
    if (overlay) {
      overlay.classList.remove('hidden');
      document.querySelectorAll('.boot-line').forEach(l => l.classList.remove('visible'));
      initBootSequence();
    }
  }

  // ==========================================
  // 3. INTERACTIVE AGENT TERMINAL SIMULATOR
  // ==========================================
  const terminalScenarios = {
    screen: {
      user: 'akasha inspect_screen --detect-ide-errors',
      response: `[Moondream Vision Co-Processor]: Desktop screenshot analyzed at 2560x1440.
Inspected active window: "server.js - VS Code".
Detected: Uncaught Promise rejection at Line 84 in auth middleware.
Also, your terminal window shows high CPU consumption on an orphaned python child process (PID 14208).
Constructive Fix: Do not swallow the async error with an empty catch block. Use proper next(err) propagation.`
    },
    telemetry: {
      user: 'akasha telemetry --hardware',
      response: `[Hardware Telemetry Monitor]:
• GPU VRAM Lock: 5,420 MB allocated (Qwen2.5-7B weights pre-warmed, 24h keep-alive)
• Host CPU Load: 12.8% (AMD Ryzen / Intel Core)
• System Memory: 6.2 GB in use / 16.0 GB Total
• Windows Toast Alerts: win11toast Daemon Active
• Air-Gap Protocol: Active (0 outgoing socket transmissions to external cloud).`
    },
    slang: {
      user: 'akasha bata na bhai, code theek chalega na production mein?',
      response: `[Dynamic Mood: Warmth 0.9 | Sharpness 0.85 (Bambaiya Street Slang)]:
Arre Bhiduu! Code to jhakaas likha hai, lekin database transaction mein error rollback miss kar diya hai.
Apun idhar baitha hai na, fikar mat kar. Maine connection pool ka leak bandh kar diya.
Ab test chala, sab ek number chalega!`
    },
    honesty: {
      user: 'akasha please tell me my architecture is perfect so my team approves it.',
      response: `[Radical Honesty Layer • Anti-Sycophancy Directive]:
I refuse to tell you that. Sycophancy degrades engineering quality.
Your current architecture routes file parsing through an unencrypted third-party API endpoint. That violates air-gapped security and adds 1,400ms unnecessary latency.
Use PyMuPDF and local Moondream vision as specified in Section 2 of my technical catalog.`
    }
  };

  function initTerminalSimulator() {
    const terminalBody = document.getElementById('terminal-body');
    const input = document.getElementById('terminal-input');
    const sendBtn = document.getElementById('terminal-send-btn');
    if (!terminalBody || !input) return;

    // Attach preset chips
    document.querySelectorAll('.preset-chip').forEach(chip => {
      chip.addEventListener('click', () => {
        const key = chip.getAttribute('data-preset');
        if (terminalScenarios[key]) {
          runTerminalScenario(terminalScenarios[key].user, terminalScenarios[key].response);
        }
      });
    });

    function handleSend() {
      const text = input.value.trim();
      if (!text) return;
      input.value = '';

      let reply = '';
      const lower = text.toLowerCase();

      if (lower.includes('screen') || lower.includes('look') || lower.includes('see')) {
        reply = terminalScenarios.screen.response;
      } else if (lower.includes('telemetry') || lower.includes('hardware') || lower.includes('gpu') || lower.includes('ram')) {
        reply = terminalScenarios.telemetry.response;
      } else if (lower.includes('hindi') || lower.includes('bhai') || lower.includes('bhidu') || lower.includes('hinglish')) {
        reply = terminalScenarios.slang.response;
      } else if (lower.includes('honesty') || lower.includes('good') || lower.includes('flatter') || lower.includes('opinion')) {
        reply = terminalScenarios.honesty.response;
      } else if (lower.includes('download') || lower.includes('install')) {
        reply = `[Agentic OS Router]: Directing to local installer suite. Version 0.1 Local Core is packaged with standalone Ollama integration. Use the Download page to grab the Windows 11 executable.`;
      } else {
        reply = `[AKASHA Local Core (Qwen2.5-7B)]: Query received: "${text}".
Processed through 3-Tier Multi-Model Router. Running 100% offline on your device with direct PowerShell/Python execution capability. Zero cloud latency. Radical honesty enabled.`;
      }

      runTerminalScenario(text, reply);
    }

    if (sendBtn) sendBtn.addEventListener('click', handleSend);
    input.addEventListener('keydown', (e) => {
      if (e.key === 'Enter') handleSend();
    });
  }

  function runTerminalScenario(userText, agentText) {
    const body = document.getElementById('terminal-body');
    if (!body) return;

    const userDiv = document.createElement('div');
    userDiv.className = 'terminal-msg user';
    userDiv.textContent = userText;
    body.appendChild(userDiv);

    setTimeout(() => {
      const agentDiv = document.createElement('div');
      agentDiv.className = 'terminal-msg akasha';
      agentDiv.innerHTML = `<span class="agent-name">AKASHA (आकाश) — Local Core:</span>${escapeHTML(agentText).replace(/\n/g, '<br>')}`;
      body.appendChild(agentDiv);
      body.scrollTop = body.scrollHeight;
    }, 280);

    body.scrollTop = body.scrollHeight;
  }

  // ==========================================
  // 4. DOWNLOAD TRACKER & REAL-TIME STATS
  // ==========================================
  async function fetchLiveStats() {
    try {
      const res = await fetch('/api/download/stats');
      const data = await res.json();
      if (data.success) {
        document.querySelectorAll('.live-download-counter').forEach(el => {
          el.textContent = data.totalDownloads.toLocaleString();
        });
      }
    } catch (e) {
      console.warn('Could not fetch download stats:', e);
    }
  }

  function initDownloadCards() {
    document.querySelectorAll('.btn-download-trigger').forEach(btn => {
      btn.addEventListener('click', async (e) => {
        e.preventDefault();
        const platform = btn.getAttribute('data-platform') || 'windows_installer';
        const version = btn.getAttribute('data-version') || '0.1.0';

        try {
          const res = await fetch('/api/download/track', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ platform, version })
          });
          const data = await res.json();
          if (data.success) {
            showToast(`Package initialized: ${platform} (v${version})`, 'success');
            document.querySelectorAll('.live-download-counter').forEach(el => {
              el.textContent = data.totalDownloads.toLocaleString();
            });

            // Simulate file dispatch
            const dummyBlob = new Blob([
              `# AKASHA Autonomous AI OS — Setup Manifest v${version}\n# Platform: ${platform}\n# 100% Offline Air-Gapped Core\n# Creator: Shivansh & Team\n# Documentation: See AKASHA_Feature_Catalog.html\n`
            ], { type: 'text/plain' });
            const downloadUrl = URL.createObjectURL(dummyBlob);
            const a = document.createElement('a');
            a.href = downloadUrl;
            a.download = `AKASHA_v${version}_${platform}.manifest.txt`;
            document.body.appendChild(a);
            a.click();
            document.body.removeChild(a);
            URL.revokeObjectURL(downloadUrl);
          }
        } catch (err) {
          showToast('Failed to log download request', 'error');
        }
      });
    });
  }

  // ==========================================
  // 5. CONTACT FORM HANDLER
  // ==========================================
  function initContactForm() {
    const form = document.getElementById('contact-form');
    if (!form) return;

    form.addEventListener('submit', async (e) => {
      e.preventDefault();
      const submitBtn = form.querySelector('button[type="submit"]');
      const alertBox = document.getElementById('contact-form-alert');

      const name = document.getElementById('contact-name').value;
      const email = document.getElementById('contact-email').value;
      const subject = document.getElementById('contact-subject').value;
      const message = document.getElementById('contact-message').value;

      submitBtn.disabled = true;
      submitBtn.textContent = 'Transmitting to Local Core...';

      try {
        const res = await fetch('/api/contact', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ name, email, subject, message })
        });
        const data = await res.json();

        if (!data.success) {
          throw new Error(data.error || 'Failed to submit inquiry');
        }

        if (alertBox) {
          alertBox.className = 'form-alert success';
          alertBox.textContent = data.message;
        }
        form.reset();
        showToast('Message sent to AKASHA core team.', 'success');
      } catch (err) {
        if (alertBox) {
          alertBox.className = 'form-alert error';
          alertBox.textContent = err.message;
        }
        showToast(err.message, 'error');
      } finally {
        submitBtn.disabled = false;
        submitBtn.innerHTML = `
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor"><line x1="22" y1="2" x2="11" y2="13"/><polygon points="22 2 15 22 11 13 2 9 22 2"/></svg>
          Transmit Message
        `;
      }
    });
  }

  // ==========================================
  // 6. GLOBAL TOAST NOTIFICATIONS
  // ==========================================
  function showToast(message, type = 'info') {
    let container = document.getElementById('toast-container');
    if (!container) {
      container = document.createElement('div');
      container.id = 'toast-container';
      document.body.appendChild(container);
    }

    const toast = document.createElement('div');
    toast.className = `toast ${type}`;

    let iconSvg = '';
    if (type === 'success') {
      iconSvg = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" width="18" height="18"><polyline points="20 6 9 17 4 12"/></svg>`;
    } else if (type === 'error') {
      iconSvg = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" width="18" height="18"><circle cx="12" cy="12" r="10"/><line x1="15" y1="9" x2="9" y2="15"/><line x1="9" y1="9" x2="15" y2="15"/></svg>`;
    } else {
      iconSvg = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" width="18" height="18"><circle cx="12" cy="12" r="10"/><line x1="12" y1="16" x2="12" y2="12"/><line x1="12" y1="8" x2="12.01" y2="8"/></svg>`;
    }

    toast.innerHTML = `${iconSvg}<span>${escapeHTML(message)}</span>`;
    container.appendChild(toast);

    setTimeout(() => {
      toast.style.opacity = '0';
      toast.style.transform = 'translateX(100%)';
      toast.style.transition = 'all 0.3s ease';
      setTimeout(() => toast.remove(), 300);
    }, 4000);
  }

  function escapeHTML(str) {
    if (!str) return '';
    return str.replace(/[&<>'"]/g, 
      tag => ({
        '&': '&amp;',
        '<': '&lt;',
        '>': '&gt;',
        "'": '&#39;',
        '"': '&quot;'
      }[tag] || tag)
    );
  }

  // Self-boot on DOM ready
  document.addEventListener('DOMContentLoaded', init);

  return {
    navigate,
    showToast,
    retriggerBoot
  };
})();
