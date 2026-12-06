/**
 * AKASHA Authentication & Session Manager
 * Handles login, registration, JWT state, role-based view permissions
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
    } catch (err) {
      console.warn('Session verification error:', err);
    }
    currentUser = null;
    updateNavUserUI();
    return null;
  }

  function updateNavUserUI() {
    const navActions = document.getElementById('nav-user-actions');
    if (!navActions) return;

    if (currentUser) {
      const isAdmin = currentUser.role === 'admin';
      navActions.innerHTML = `
        <div class="user-nav-badge">
          <span>${escapeHTML(currentUser.name)}</span>
          <span class="role-tag ${isAdmin ? 'admin' : ''}">${escapeHTML(currentUser.role)}</span>
        </div>
        ${
          isAdmin
            ? `<button class="btn btn-sm btn-ghost" onclick="window.AKASHA_APP.navigate('admin')">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor"><path d="M12 2v20M17 5H9.5a3.5 3.5 0 0 0 0 7h5a3.5 3.5 0 0 1 0 7H6"/></svg>
                Admin Panel
              </button>`
            : ''
        }
        <button class="btn btn-sm btn-ghost" onclick="window.AKASHA_AUTH.logout()">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor"><path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4M16 17l5-5-5-5M21 12H9"/></svg>
          Sign Out
        </button>
      `;
    } else {
      navActions.innerHTML = `
        <button class="btn btn-sm btn-ghost" onclick="window.AKASHA_APP.navigate('auth')">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor"><path d="M15 3h4a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-4M10 17l5-5-5-5M15 12H3"/></svg>
          Sign In
        </button>
        <button class="btn btn-sm btn-primary" onclick="window.AKASHA_APP.navigate('download')">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4M7 10l5 5 5-5M12 15V3"/></svg>
          Download v0.1
        </button>
      `;
    }
  }

  async function login(email, password) {
    try {
      const res = await fetch('/api/auth/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email, password })
      });
      const data = await res.json();
      if (!data.success) {
        throw new Error(data.error || 'Failed to authenticate');
      }
      currentUser = data.user;
      updateNavUserUI();
      window.AKASHA_APP.showToast('Authentication confirmed. Welcome, ' + currentUser.name, 'success');
      
      if (currentUser.role === 'admin') {
        window.AKASHA_APP.navigate('admin');
      } else {
        window.AKASHA_APP.navigate('home');
      }
      return data;
    } catch (err) {
      window.AKASHA_APP.showToast(err.message, 'error');
      throw err;
    }
  }

  async function register(name, email, password) {
    try {
      const res = await fetch('/api/auth/register', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name, email, password })
      });
      const data = await res.json();
      if (!data.success) {
        throw new Error(data.error || 'Registration failed');
      }
      currentUser = data.user;
      updateNavUserUI();
      window.AKASHA_APP.showToast('Account registered successfully. Sovereign access granted.', 'success');
      window.AKASHA_APP.navigate('home');
      return data;
    } catch (err) {
      window.AKASHA_APP.showToast(err.message, 'error');
      throw err;
    }
  }

  async function logout() {
    try {
      await fetch('/api/auth/logout', { method: 'POST' });
    } catch (e) {}
    currentUser = null;
    updateNavUserUI();
    window.AKASHA_APP.showToast('Session terminated. Signed out.', 'success');
    window.AKASHA_APP.navigate('home');
  }

  function fillDemoCredentials(type) {
    const emailInput = document.getElementById('auth-email');
    const passInput = document.getElementById('auth-password');
    if (!emailInput || !passInput) return;

    // Passwords are never shipped to the browser: only the email is filled in.
    emailInput.value = type === 'admin' ? 'admin@akasha.local' : 'shivansh@akasha.local';
    passInput.value = '';
    passInput.focus();
    window.AKASHA_APP.showToast('Email filled. Enter the password set on the server.', 'success');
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

  return {
    checkSession,
    getUser: () => currentUser,
    login,
    register,
    logout,
    fillDemoCredentials
  };
})();
