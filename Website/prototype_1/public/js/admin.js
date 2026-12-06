/**
 * AKASHA Admin Control Suite & User Management Engine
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

  function switchTab(tabId) {
    document.querySelectorAll('.admin-nav-btn').forEach(btn => btn.classList.remove('active'));
    document.querySelectorAll('.admin-tab-pane').forEach(pane => pane.classList.remove('active'));

    const activeBtn = document.querySelector(`.admin-nav-btn[data-tab="${tabId}"]`);
    const activePane = document.getElementById(`admin-pane-${tabId}`);
    if (activeBtn) activeBtn.classList.add('active');
    if (activePane) activePane.classList.add('active');
  }

  async function loadOverview() {
    try {
      const res = await fetch('/api/admin/overview');
      const data = await res.json();
      if (!data.success) throw new Error(data.error);

      overviewData = data;
      renderOverviewCards(data.stats, data.systemInfo);
    } catch (err) {
      console.error('Failed to load overview:', err);
    }
  }

  function renderOverviewCards(stats, sys) {
    const el = document.getElementById('admin-metrics-row');
    if (!el) return;

    el.innerHTML = `
      <div class="metric-card">
        <div class="metric-card-top">
          <span class="metric-label">Registered Users</span>
          <div class="metric-icon">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor"><path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/></svg>
          </div>
        </div>
        <div class="metric-val">${stats.totalUsers}</div>
        <div class="metric-sub">${stats.activeUsers} active accounts</div>
      </div>

      <div class="metric-card">
        <div class="metric-card-top">
          <span class="metric-label">Total Downloads</span>
          <div class="metric-icon">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4M7 10l5 5 5-5M12 15V3"/></svg>
          </div>
        </div>
        <div class="metric-val">${stats.totalDownloads}</div>
        <div class="metric-sub">Local packages dispatched</div>
      </div>

      <div class="metric-card">
        <div class="metric-card-top">
          <span class="metric-label">Inquiries</span>
          <div class="metric-icon">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor"><path d="M4 4h16c1.1 0 2 .9 2 2v12c0 1.1-.9 2-2 2H4c-1.1 0-2-.9-2-2V6c0-1.1.9-2 2-2z"/><polyline points="22,6 12,13 2,6"/></svg>
          </div>
        </div>
        <div class="metric-val">${stats.totalMessages}</div>
        <div class="metric-sub">${stats.newMessages} pending review</div>
      </div>

      <div class="metric-card">
        <div class="metric-card-top">
          <span class="metric-label">System Health</span>
          <div class="metric-icon" style="background: rgba(16, 185, 129, 0.15); color: #34d399;">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor"><path d="M22 12h-4l-3 9L9 3l-3 9H2"/></svg>
          </div>
        </div>
        <div class="metric-val" style="font-size: 1.4rem; padding-top: 6px;">NOMINAL</div>
        <div class="metric-sub">Uptime: ${sys.uptimeHours}h • Node ${sys.nodeVersion}</div>
      </div>
    `;

    const sysEl = document.getElementById('admin-sys-specs');
    if (sysEl) {
      sysEl.innerHTML = `
        <div class="system-spec-box">
          <div class="label">Host Platform & OS</div>
          <div class="val">${sys.platform.toUpperCase()} (${sys.release})</div>
        </div>
        <div class="system-spec-box">
          <div class="label">Physical Memory (RAM)</div>
          <div class="val">${sys.freeMemMB} MB Free / ${sys.totalMemMB} MB Total</div>
        </div>
        <div class="system-spec-box">
          <div class="label">AKASHA Core Target</div>
          <div class="val">${sys.akashaVersion}</div>
        </div>
        <div class="system-spec-box">
          <div class="label">Database Storage</div>
          <div class="val">node:sqlite (WAL Active)</div>
        </div>
      `;
    }
  }

  async function loadUsers(searchQuery = '') {
    try {
      const url = searchQuery ? `/api/admin/users?q=${encodeURIComponent(searchQuery)}` : '/api/admin/users';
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
    const tbody = document.getElementById('admin-users-tbody');
    if (!tbody) return;

    if (!users || users.length === 0) {
      tbody.innerHTML = `<tr><td colspan="7" style="text-align: center; color: var(--text-muted); padding: 30px;">No registered accounts found matching query.</td></tr>`;
      return;
    }

    const currentAdminId = window.AKASHA_AUTH.getUser()?.id;

    tbody.innerHTML = users.map(u => {
      const isSelf = u.id === currentAdminId;
      const dateStr = new Date(u.created_at).toLocaleDateString();
      const lastLoginStr = u.last_login ? new Date(u.last_login).toLocaleDateString() : 'Never';

      return `
        <tr>
          <td style="font-family: var(--font-mono); color: var(--text-muted);">#${u.id}</td>
          <td><strong>${escapeHTML(u.name)}</strong></td>
          <td style="font-family: var(--font-mono); font-size: 0.84rem;">${escapeHTML(u.email)}</td>
          <td><span class="badge-role ${u.role}">${u.role}</span></td>
          <td><span class="badge-status ${u.status}">${u.status}</span></td>
          <td style="font-size: 0.8rem; color: var(--text-muted);">${dateStr}</td>
          <td>
            <div class="action-buttons-cell">
              ${
                !isSelf
                  ? `
                  <button class="btn-icon-action ${u.status === 'active' ? 'warning' : 'success'}" 
                          title="${u.status === 'active' ? 'Suspend account' : 'Reactivate account'}"
                          onclick="window.AKASHA_ADMIN.toggleUserStatus(${u.id}, '${u.status === 'active' ? 'suspended' : 'active'}')">
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor"><circle cx="12" cy="12" r="10"/><line x1="4.93" y1="4.93" x2="19.07" y2="19.07"/></svg>
                  </button>
                  <button class="btn-icon-action" 
                          title="${u.role === 'admin' ? 'Demote to regular user' : 'Promote to Admin'}"
                          onclick="window.AKASHA_ADMIN.toggleUserRole(${u.id}, '${u.role === 'admin' ? 'user' : 'admin'}')">
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor"><polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/></svg>
                  </button>
                  <button class="btn-icon-action danger" 
                          title="Delete user permanently"
                          onclick="window.AKASHA_ADMIN.deleteUser(${u.id}, '${escapeHTML(u.email)}')">
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor"><polyline points="3 6 5 6 21 6"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/></svg>
                  </button>
                  `
                  : `<span style="font-size: 0.75rem; color: var(--accent-orange); font-family: var(--font-mono);">(Active Session)</span>`
              }
            </div>
          </td>
        </tr>
      `;
    }).join('');
  }

  async function toggleUserStatus(userId, newStatus) {
    if (!confirm(`Are you sure you want to change user #${userId} status to '${newStatus}'?`)) return;
    try {
      const res = await fetch(`/api/admin/users/${userId}/status`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ status: newStatus })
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

  async function toggleUserRole(userId, newRole) {
    if (!confirm(`Promote / Alter user #${userId} role to '${newRole}'?`)) return;
    try {
      const res = await fetch(`/api/admin/users/${userId}/role`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ role: newRole })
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

  async function deleteUser(userId, userEmail) {
    if (!confirm(`Permanently delete account ${userEmail}? This action cannot be undone.`)) return;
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
    const tbody = document.getElementById('admin-messages-tbody');
    if (!tbody) return;

    if (!messages || messages.length === 0) {
      tbody.innerHTML = `<tr><td colspan="6" style="text-align: center; color: var(--text-muted); padding: 30px;">No contact inquiries received.</td></tr>`;
      return;
    }

    tbody.innerHTML = messages.map(m => {
      const dateStr = new Date(m.created_at).toLocaleString();
      return `
        <tr>
          <td style="font-family: var(--font-mono); color: var(--text-muted);">#${m.id}</td>
          <td><strong>${escapeHTML(m.name)}</strong><br><span style="font-size: 0.78rem; color: var(--text-muted); font-family: var(--font-mono);">${escapeHTML(m.email)}</span></td>
          <td style="font-weight: 600; color: #fff;">${escapeHTML(m.subject)}</td>
          <td style="max-width: 320px; font-size: 0.85rem; color: var(--text-secondary); line-height: 1.4;">${escapeHTML(m.message)}</td>
          <td><span class="badge-status ${m.status}">${m.status}</span></td>
          <td>
            <div class="action-buttons-cell">
              <button class="btn-icon-action success" title="Mark Resolved" onclick="window.AKASHA_ADMIN.updateMessageStatus(${m.id}, 'resolved')">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor"><polyline points="20 6 9 17 4 12"/></svg>
              </button>
              <button class="btn-icon-action warning" title="Mark Reviewed" onclick="window.AKASHA_ADMIN.updateMessageStatus(${m.id}, 'reviewed')">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor"><circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/></svg>
              </button>
              <button class="btn-icon-action danger" title="Delete Inquiry" onclick="window.AKASHA_ADMIN.deleteMessage(${m.id})">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor"><polyline points="3 6 5 6 21 6"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6"/></svg>
              </button>
            </div>
          </td>
        </tr>
      `;
    }).join('');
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

      const feedEl = document.getElementById('admin-audit-feed');
      if (!feedEl) return;

      if (!data.logs || data.logs.length === 0) {
        feedEl.innerHTML = `<div style="color: var(--text-muted); text-align: center; padding: 20px;">No audit events logged yet.</div>`;
        return;
      }

      feedEl.innerHTML = data.logs.map(log => {
        const timeStr = new Date(log.created_at).toLocaleTimeString() + ' ' + new Date(log.created_at).toLocaleDateString();
        const userLabel = log.user_email ? `${log.user_email}` : 'SYSTEM / ANONYMOUS';
        return `
          <div class="audit-log-entry">
            <span class="audit-time">[${timeStr}]</span>
            <span class="audit-action">${escapeHTML(log.action)}</span>
            <span class="audit-details">${escapeHTML(log.details)} (${userLabel})</span>
          </div>
        `;
      }).join('');
    } catch (err) {
      console.error('Failed to load audit logs:', err);
    }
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
