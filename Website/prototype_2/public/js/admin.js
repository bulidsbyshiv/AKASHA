/**
 * AKASHA Prototype 2 - Admin Suite Controller
 */

window.AKASHA_ADMIN = (function () {
  let overviewData = null;
  let currentUsers = [];
  let currentMessages = [];

  async function init() {
    const user = window.AKASHA_AUTH.getUser();
    if (!user || user.role !== 'admin') {
      window.AKASHA_APP.showToast('Administrator privileges required.', 'error');
      window.AKASHA_APP.navigate('home');
      return;
    }
    await loadOverview();
    await loadUsers();
    await loadMessages();
    await loadAuditLogs();
  }

  function switchTab(tabKey) {
    document.querySelectorAll('.admin-nav-tab').forEach(b => b.classList.remove('active'));
    document.querySelectorAll('.admin-tab-content').forEach(p => p.classList.remove('active'));

    const activeBtn = document.querySelector(`.admin-nav-tab[data-tab="${tabKey}"]`);
    const activePane = document.getElementById(`tab-pane-${tabKey}`);
    if (activeBtn) activeBtn.classList.add('active');
    if (activePane) activePane.classList.add('active');
  }

  async function loadOverview() {
    try {
      const res = await fetch('/api/admin/overview');
      const data = await res.json();
      if (!data.success) throw new Error(data.error);

      overviewData = data;
      renderKPIs(data.stats);
      renderHostSpecs(data.systemInfo);
    } catch (err) {
      console.error('Failed to load overview:', err);
    }
  }

  function renderKPIs(stats) {
    const kpiRow = document.getElementById('admin-kpi-row');
    if (!kpiRow) return;

    kpiRow.innerHTML = `
      <div class="kpi-block">
        <div class="kpi-head">
          <span class="kpi-label">Registered Accounts</span>
          <div class="kpi-icon-box">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor"><path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/></svg>
          </div>
        </div>
        <div class="kpi-val">${stats.totalUsers}</div>
        <div class="kpi-desc">${stats.activeUsers} active profiles</div>
      </div>

      <div class="kpi-block">
        <div class="kpi-head">
          <span class="kpi-label">Local Packages Dispatched</span>
          <div class="kpi-icon-box">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4M7 10l5 5 5-5M12 15V3"/></svg>
          </div>
        </div>
        <div class="kpi-val">${stats.totalDownloads}</div>
        <div class="kpi-desc">Verified installer downloads</div>
      </div>

      <div class="kpi-block">
        <div class="kpi-head">
          <span class="kpi-label">Direct Inquiries</span>
          <div class="kpi-icon-box">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor"><path d="M4 4h16c1.1 0 2 .9 2 2v12c0 1.1-.9 2-2 2H4c-1.1 0-2-.9-2-2V6c0-1.1.9-2 2-2z"/><polyline points="22,6 12,13 2,6"/></svg>
          </div>
        </div>
        <div class="kpi-val">${stats.totalMessages}</div>
        <div class="kpi-desc">${stats.newMessages} pending review</div>
      </div>

      <div class="kpi-block">
        <div class="kpi-head">
          <span class="kpi-label">Database Health</span>
          <div class="kpi-icon-box" style="background: rgba(16, 185, 129, 0.15); color: #34d399;">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor"><polyline points="22 12 18 12 15 21 9 3 6 12 2 12"/></svg>
          </div>
        </div>
        <div class="kpi-val" style="font-size: 1.35rem; padding-top: 5px;">NOMINAL</div>
        <div class="kpi-desc">SQLite WAL active - Zero latency</div>
      </div>
    `;
  }

  function renderHostSpecs(sys) {
    const el = document.getElementById('admin-host-specs');
    if (!el) return;

    el.innerHTML = `
      <div class="host-spec-card">
        <div class="lbl">Operating System</div>
        <div class="val">${sys.platform.toUpperCase()} (${sys.release})</div>
      </div>
      <div class="host-spec-card">
        <div class="lbl">Memory Allocation</div>
        <div class="val">${sys.freeMemMB} MB Free / ${sys.totalMemMB} MB RAM</div>
      </div>
      <div class="host-spec-card">
        <div class="lbl">Local Core Engine</div>
        <div class="val">${sys.akashaCore}</div>
      </div>
      <div class="host-spec-card">
        <div class="lbl">Node.js Runtime</div>
        <div class="val">${sys.nodeVersion} (Uptime: ${sys.uptimeHours}h)</div>
      </div>
    `;
  }

  async function loadUsers(search = '') {
    try {
      const url = search ? `/api/admin/users?q=${encodeURIComponent(search)}` : '/api/admin/users';
      const res = await fetch(url);
      const data = await res.json();
      if (!data.success) throw new Error(data.error);

      currentUsers = data.users;
      renderUsersTable(currentUsers);
    } catch (err) {
      console.error('Failed to load users:', err);
    }
  }

  function renderUsersTable(users) {
    const tbody = document.getElementById('admin-users-table-body');
    if (!tbody) return;

    if (!users || users.length === 0) {
      tbody.innerHTML = `<tr><td colspan="7" style="text-align: center; color: var(--text-muted); padding: 25px;">No accounts found.</td></tr>`;
      return;
    }

    const currentAdminId = window.AKASHA_AUTH.getUser()?.id;

    tbody.innerHTML = users.map(u => {
      const isSelf = u.id === currentAdminId;
      const createdStr = new Date(u.created_at).toLocaleDateString();

      return `
        <tr>
          <td style="font-family: var(--font-mono); color: var(--text-muted);">#${u.id}</td>
          <td><strong>${escapeHTML(u.name)}</strong></td>
          <td style="font-family: var(--font-mono); font-size: 0.82rem;">${escapeHTML(u.email)}</td>
          <td><span class="role-badge ${u.role}">${u.role}</span></td>
          <td><span class="status-badge ${u.status}">${u.status}</span></td>
          <td style="font-size: 0.78rem; color: var(--text-muted);">${createdStr}</td>
          <td>
            <div class="action-row-buttons">
              ${
                !isSelf
                  ? `
                  <button class="btn-table-action ${u.status === 'active' ? 'warning' : 'success'}" 
                          title="${u.status === 'active' ? 'Suspend account' : 'Reactivate account'}"
                          onclick="window.AKASHA_ADMIN.toggleUserStatus(${u.id}, '${u.status === 'active' ? 'suspended' : 'active'}')">
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor"><circle cx="12" cy="12" r="10"/><line x1="4.93" y1="4.93" x2="19.07" y2="19.07"/></svg>
                  </button>
                  <button class="btn-table-action" 
                          title="${u.role === 'admin' ? 'Demote to regular user' : 'Promote to Admin'}"
                          onclick="window.AKASHA_ADMIN.toggleUserRole(${u.id}, '${u.role === 'admin' ? 'user' : 'admin'}')">
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor"><polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/></svg>
                  </button>
                  <button class="btn-table-action danger" 
                          title="Delete user"
                          onclick="window.AKASHA_ADMIN.deleteUser(${u.id}, '${escapeHTML(u.email)}')">
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor"><polyline points="3 6 5 6 21 6"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/></svg>
                  </button>
                  `
                  : `<span style="font-size: 0.72rem; color: var(--accent-orange); font-family: var(--font-mono);">(Active)</span>`
              }
            </div>
          </td>
        </tr>
      `;
    }).join('');
  }

  async function toggleUserStatus(userId, status) {
    if (!confirm(`Change user #${userId} status to '${status}'?`)) return;
    try {
      const res = await fetch(`/api/admin/users/${userId}/status`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ status })
      });
      const data = await res.json();
      if (!data.success) throw new Error(data.error);

      window.AKASHA_APP.showToast(data.message, 'success');
      await loadUsers();
      await loadOverview();
    } catch (err) {
      window.AKASHA_APP.showToast(err.message, 'error');
    }
  }

  async function toggleUserRole(userId, role) {
    if (!confirm(`Update user #${userId} role to '${role}'?`)) return;
    try {
      const res = await fetch(`/api/admin/users/${userId}/role`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ role })
      });
      const data = await res.json();
      if (!data.success) throw new Error(data.error);

      window.AKASHA_APP.showToast(data.message, 'success');
      await loadUsers();
      await loadOverview();
    } catch (err) {
      window.AKASHA_APP.showToast(err.message, 'error');
    }
  }

  async function deleteUser(userId, email) {
    if (!confirm(`Permanently delete account ${email}?`)) return;
    try {
      const res = await fetch(`/api/admin/users/${userId}`, { method: 'DELETE' });
      const data = await res.json();
      if (!data.success) throw new Error(data.error);

      window.AKASHA_APP.showToast(data.message, 'success');
      await loadUsers();
      await loadOverview();
    } catch (err) {
      window.AKASHA_APP.showToast(err.message, 'error');
    }
  }

  async function loadMessages() {
    try {
      const res = await fetch('/api/admin/messages');
      const data = await res.json();
      if (!data.success) throw new Error(data.error);

      currentMessages = data.messages;
      renderMessagesTable(currentMessages);
    } catch (err) {
      console.error('Failed to load messages:', err);
    }
  }

  function renderMessagesTable(messages) {
    const tbody = document.getElementById('admin-messages-table-body');
    if (!tbody) return;

    if (!messages || messages.length === 0) {
      tbody.innerHTML = `<tr><td colspan="6" style="text-align: center; color: var(--text-muted); padding: 25px;">No inquiry messages found.</td></tr>`;
      return;
    }

    tbody.innerHTML = messages.map(m => `
      <tr>
        <td style="font-family: var(--font-mono); color: var(--text-muted);">#${m.id}</td>
        <td><strong>${escapeHTML(m.name)}</strong><br><span style="font-size: 0.76rem; color: var(--text-muted); font-family: var(--font-mono);">${escapeHTML(m.email)}</span></td>
        <td style="font-weight: 600; color: #fff;">${escapeHTML(m.subject)}</td>
        <td style="max-width: 300px; font-size: 0.82rem; color: var(--text-secondary); line-height: 1.4;">${escapeHTML(m.message)}</td>
        <td><span class="status-badge ${m.status}">${m.status}</span></td>
        <td>
          <div class="action-row-buttons">
            <button class="btn-table-action success" title="Mark Resolved" onclick="window.AKASHA_ADMIN.updateMessageStatus(${m.id}, 'resolved')">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor"><polyline points="20 6 9 17 4 12"/></svg>
            </button>
            <button class="btn-table-action danger" title="Delete Inquiry" onclick="window.AKASHA_ADMIN.deleteMessage(${m.id})">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor"><polyline points="3 6 5 6 21 6"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6"/></svg>
            </button>
          </div>
        </td>
      </tr>
    `).join('');
  }

  async function updateMessageStatus(id, status) {
    try {
      const res = await fetch(`/api/admin/messages/${id}/status`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ status })
      });
      const data = await res.json();
      if (!data.success) throw new Error(data.error);

      window.AKASHA_APP.showToast(data.message, 'success');
      await loadMessages();
      await loadOverview();
    } catch (err) {
      window.AKASHA_APP.showToast(err.message, 'error');
    }
  }

  async function deleteMessage(id) {
    if (!confirm(`Delete message #${id}?`)) return;
    try {
      const res = await fetch(`/api/admin/messages/${id}`, { method: 'DELETE' });
      const data = await res.json();
      if (!data.success) throw new Error(data.error);

      window.AKASHA_APP.showToast(data.message, 'success');
      await loadMessages();
      await loadOverview();
    } catch (err) {
      window.AKASHA_APP.showToast(err.message, 'error');
    }
  }

  async function loadAuditLogs() {
    try {
      const res = await fetch('/api/admin/audit-logs');
      const data = await res.json();
      if (!data.success) throw new Error(data.error);

      const feed = document.getElementById('admin-audit-stream');
      if (!feed) return;

      if (!data.logs || data.logs.length === 0) {
        feed.innerHTML = `<div style="color: var(--text-muted); text-align: center; padding: 18px;">No audit logs registered yet.</div>`;
        return;
      }

      feed.innerHTML = data.logs.map(log => {
        const timeStr = new Date(log.created_at).toLocaleTimeString() + ' ' + new Date(log.created_at).toLocaleDateString();
        const userStr = log.user_email ? log.user_email : 'SYSTEM';
        return `
          <div class="audit-row">
            <span class="audit-stamp">[${timeStr}]</span>
            <span class="audit-tag">${escapeHTML(log.action)}</span>
            <span class="audit-info">${escapeHTML(log.details)} (${userStr})</span>
          </div>
        `;
      }).join('');
    } catch (err) {
      console.error('Failed to load audit logs:', err);
    }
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
    init,
    switchTab,
    loadUsers,
    toggleUserStatus,
    toggleUserRole,
    deleteUser,
    updateMessageStatus,
    deleteMessage
  };
})();
