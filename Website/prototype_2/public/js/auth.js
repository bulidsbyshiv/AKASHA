/**
 * AKASHA Prototype 2 - Auth and Session Engine
 * Split-Deck Cybernetic Auth Modal Handler
 */

window.AKASHA_AUTH = (function () {
  let currentUser = null;

  async function checkSession() {
    try {
      const res = await fetch('/api/auth/me');
      const data = await res.json();
      if (data.success && data.user) {
        currentUser = data.user;
        updateNavUserUI();
        return currentUser;
      }
    } catch (e) {
      console.warn('Session check failed:', e);
    }
    currentUser = null;
    updateNavUserUI();
    return null;
  }

  function updateNavUserUI() {
    const slot = document.getElementById('nav-auth-slot');
    if (!slot) return;

    if (currentUser) {
      const isAdmin = currentUser.role === 'admin';
      slot.innerHTML = `
        <div style="display: flex; align-items: center; gap: 8px; font-family: var(--font-mono); font-size: 0.78rem; background: rgba(255,255,255,0.05); padding: 5px 10px; border-radius: var(--radius-xs); border: 1px solid var(--border-subtle);">
          <span style="color: #ffffff;">${escapeHTML(currentUser.name)}</span>
          <span style="background: ${isAdmin ? 'rgba(0,245,160,0.15)' : 'rgba(255,255,255,0.1)'}; color: ${isAdmin ? 'var(--accent-emerald)' : '#94a3b8'}; padding: 1px 6px; border-radius: 2px; font-size: 0.7rem; font-weight: 700;">${escapeHTML(currentUser.role.toUpperCase())}</span>
        </div>
        ${
          isAdmin
            ? `<button class="btn btn-sm btn-outline" onclick="window.AKASHA_APP.navigate('admin')">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" width="13" height="13"><path d="M12 2v20M17 5H9.5a3.5 3.5 0 0 0 0 7h5a3.5 3.5 0 0 1 0 7H6"/></svg>
                Admin Panel
              </button>`
            : ''
        }
        <button class="btn btn-sm btn-outline" onclick="window.AKASHA_AUTH.logout()">
          Sign Out
        </button>
      `;
    } else {
      slot.innerHTML = `
        <button class="btn btn-sm btn-outline" onclick="window.AKASHA_APP.openAuth()">Sign In</button>
        <button class="btn btn-sm btn-primary" onclick="window.AKASHA_APP.navigate('download')">Download v0.2</button>
      `;
    }
  }

  function switchTab(mode) {
    const loginForm = document.getElementById('login-form');
    const regForm = document.getElementById('register-form');
    const tabLogin = document.getElementById('tab-btn-login');
    const tabReg = document.getElementById('tab-btn-register');
    const title = document.getElementById('auth-modal-title');
    const feedback = document.getElementById('auth-feedback');

    if (feedback) feedback.style.display = 'none';

    if (mode === 'login') {
      loginForm.style.display = 'flex';
      regForm.style.display = 'none';
      tabLogin.classList.add('active');
      tabReg.classList.remove('active');
      if (title) title.textContent = 'Sign In';
    } else {
      loginForm.style.display = 'none';
      regForm.style.display = 'flex';
      tabLogin.classList.remove('active');
      tabReg.classList.add('active');
      if (title) title.textContent = 'Create Account';
    }
  }

  async function handleLogin(e) {
    e.preventDefault();
    const email = document.getElementById('login-email').value;
    const password = document.getElementById('login-password').value;
    const btn = document.getElementById('login-submit-btn');
    const feedback = document.getElementById('auth-feedback');

    btn.disabled = true;
    btn.textContent = 'Verifying...';

    try {
      const res = await fetch('/api/auth/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email, password })
      });
      const data = await res.json();
      if (!data.success) throw new Error(data.error || 'Login failed');

      currentUser = data.user;
      updateNavUserUI();
      window.AKASHA_APP.closeAuth();
      window.AKASHA_APP.showToast(`Signed in: ${currentUser.name} (${currentUser.role})`, 'success');

      if (currentUser.role === 'admin') {
        window.AKASHA_APP.navigate('admin');
      }
    } catch (err) {
      if (feedback) {
        feedback.style.display = 'block';
        feedback.style.background = 'rgba(244, 63, 94, 0.1)';
        feedback.style.color = 'var(--accent-red)';
        feedback.style.border = '1px solid rgba(244, 63, 94, 0.3)';
        feedback.textContent = err.message;
      }
      window.AKASHA_APP.showToast(err.message, 'error');
    } finally {
      btn.disabled = false;
      btn.textContent = 'Authenticate Session';
    }
  }

  async function handleRegister(e) {
    e.preventDefault();
    const name = document.getElementById('reg-name').value;
    const email = document.getElementById('reg-email').value;
    const password = document.getElementById('reg-password').value;
    const btn = document.getElementById('reg-submit-btn');
    const feedback = document.getElementById('auth-feedback');

    btn.disabled = true;
    btn.textContent = 'Registering...';

    try {
      const res = await fetch('/api/auth/register', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name, email, password })
      });
      const data = await res.json();
      if (!data.success) throw new Error(data.error || 'Registration failed');

      currentUser = data.user;
      updateNavUserUI();
      window.AKASHA_APP.closeAuth();
      window.AKASHA_APP.showToast(`Account created: ${currentUser.name}`, 'success');
    } catch (err) {
      if (feedback) {
        feedback.style.display = 'block';
        feedback.style.background = 'rgba(244, 63, 94, 0.1)';
        feedback.style.color = 'var(--accent-red)';
        feedback.style.border = '1px solid rgba(244, 63, 94, 0.3)';
        feedback.textContent = err.message;
      }
      window.AKASHA_APP.showToast(err.message, 'error');
    } finally {
      btn.disabled = false;
      btn.textContent = 'Register Local Account';
    }
  }

  async function logout() {
    try {
      await fetch('/api/auth/logout', { method: 'POST' });
    } catch (e) {}
    currentUser = null;
    updateNavUserUI();
    window.AKASHA_APP.showToast('Session ended. Signed out.', 'success');
    window.AKASHA_APP.navigate('home');
  }

  function fillDemo(role) {
    switchTab('login');
    const emailField = document.getElementById('login-email');
    const passField = document.getElementById('login-password');
    if (!emailField || !passField) return;

    // Passwords are never shipped to the browser: only the email is filled in.
    emailField.value = role === 'admin' ? 'admin@akasha.local' : 'shivansh@akasha.local';
    passField.value = '';
    passField.focus();
    window.AKASHA_APP.showToast('Email filled. Enter the password set on the server.', 'success');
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

  return {
    checkSession,
    getUser: () => currentUser,
    switchTab,
    handleLogin,
    handleRegister,
    logout,
    fillDemo
  };
})();
