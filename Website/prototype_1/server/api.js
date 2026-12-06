const express = require('express');
const router = express.Router();
const bcrypt = require('bcryptjs');
const os = require('node:os');
const { db } = require('./db');
const { generateToken, requireAuth, requireAdmin, optionalAuth } = require('./auth');

// ==========================================
// 1. AUTHENTICATION CONTROLLER
// ==========================================

router.post('/auth/register', (req, res) => {
  try {
    const { name, email, password } = req.body;

    if (!name || typeof name !== 'string' || name.trim().length < 2) {
      return res.status(400).json({ success: false, error: 'Full name must be at least 2 characters.' });
    }

    if (!email || typeof email !== 'string' || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim())) {
      return res.status(400).json({ success: false, error: 'Please provide a valid email address.' });
    }

    if (!password || typeof password !== 'string' || password.length < 6) {
      return res.status(400).json({ success: false, error: 'Password must be at least 6 characters in length.' });
    }

    const cleanEmail = email.trim().toLowerCase();
    const cleanName = name.trim();

    // Check if user already exists
    const checkStmt = db.prepare('SELECT id FROM users WHERE email = ?');
    const existing = checkStmt.get(cleanEmail);
    if (existing) {
      return res.status(409).json({ success: false, error: 'An account with this email address already exists.' });
    }

    // Hash password
    const salt = bcrypt.genSaltSync(10);
    const passwordHash = bcrypt.hashSync(password, salt);

    // Insert user
    const insertStmt = db.prepare(`
      INSERT INTO users (name, email, password_hash, role, status, created_at)
      VALUES (?, ?, ?, 'user', 'active', CURRENT_TIMESTAMP)
    `);
    const result = insertStmt.run(cleanName, cleanEmail, passwordHash);
    const userId = Number(result.lastInsertRowid);

    // Audit log
    const auditStmt = db.prepare('INSERT INTO audit_logs (user_id, action, details) VALUES (?, ?, ?)');
    auditStmt.run(userId, 'USER_REGISTER', `New user registered: ${cleanEmail}`);

    const user = {
      id: userId,
      name: cleanName,
      email: cleanEmail,
      role: 'user'
    };

    const token = generateToken(user);

    // Set secure HTTP-only cookie
    res.cookie('akasha_token', token, {
      httpOnly: true,
      secure: process.env.NODE_ENV === 'production',
      sameSite: 'lax',
      maxAge: 7 * 24 * 60 * 60 * 1000 // 7 days
    });

    return res.status(201).json({
      success: true,
      message: 'Account created successfully.',
      token,
      user
    });
  } catch (err) {
    console.error('Registration error:', err);
    return res.status(500).json({ success: false, error: 'Internal server error during account creation.' });
  }
});

router.post('/auth/login', (req, res) => {
  try {
    const { email, password } = req.body;

    if (!email || !password) {
      return res.status(400).json({ success: false, error: 'Both email and password are required.' });
    }

    const cleanEmail = email.trim().toLowerCase();

    const stmt = db.prepare('SELECT id, name, email, password_hash, role, status FROM users WHERE email = ?');
    const user = stmt.get(cleanEmail);

    if (!user) {
      return res.status(401).json({ success: false, error: 'Invalid credentials. User not found.' });
    }

    if (user.status !== 'active') {
      return res.status(403).json({ success: false, error: 'Account is currently suspended. Please contact admin.' });
    }

    const isMatch = bcrypt.compareSync(password, user.password_hash);
    if (!isMatch) {
      return res.status(401).json({ success: false, error: 'Invalid email or password.' });
    }

    // Update last_login
    db.prepare("UPDATE users SET last_login = CURRENT_TIMESTAMP WHERE id = ?").run(user.id);

    // Audit log
    const auditStmt = db.prepare('INSERT INTO audit_logs (user_id, action, details) VALUES (?, ?, ?)');
    auditStmt.run(user.id, 'USER_LOGIN', `User signed in from ${req.ip || 'local'}`);

    const userData = {
      id: user.id,
      name: user.name,
      email: user.email,
      role: user.role
    };

    const token = generateToken(userData);

    res.cookie('akasha_token', token, {
      httpOnly: true,
      secure: process.env.NODE_ENV === 'production',
      sameSite: 'lax',
      maxAge: 7 * 24 * 60 * 60 * 1000
    });

    return res.json({
      success: true,
      message: 'Welcome back to AKASHA.',
      token,
      user: userData
    });
  } catch (err) {
    console.error('Login error:', err);
    return res.status(500).json({ success: false, error: 'Internal server error during authentication.' });
  }
});

router.post('/auth/logout', (req, res) => {
  res.clearCookie('akasha_token');
  return res.json({ success: true, message: 'Signed out successfully.' });
});

router.get('/auth/me', requireAuth, (req, res) => {
  return res.json({
    success: true,
    user: {
      id: req.user.id,
      name: req.user.name,
      email: req.user.email,
      role: req.user.role,
      status: req.user.status
    }
  });
});

// ==========================================
// 2. CONTACT US & FEEDBACK
// ==========================================

router.post('/contact', (req, res) => {
  try {
    const { name, email, subject, message } = req.body;

    if (!name || !name.trim()) {
      return res.status(400).json({ success: false, error: 'Please enter your name.' });
    }
    if (!email || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim())) {
      return res.status(400).json({ success: false, error: 'Please enter a valid email address.' });
    }
    if (!subject || !subject.trim()) {
      return res.status(400).json({ success: false, error: 'Please specify a subject for your message.' });
    }
    if (!message || message.trim().length < 10) {
      return res.status(400).json({ success: false, error: 'Message must be at least 10 characters.' });
    }

    const clientIp = req.headers['x-forwarded-for'] || req.socket.remoteAddress || '127.0.0.1';

    const insertStmt = db.prepare(`
      INSERT INTO contact_messages (name, email, subject, message, status, ip_address, created_at)
      VALUES (?, ?, ?, ?, 'new', ?, CURRENT_TIMESTAMP)
    `);
    insertStmt.run(name.trim(), email.trim().toLowerCase(), subject.trim(), message.trim(), String(clientIp));

    // Audit log
    const auditStmt = db.prepare('INSERT INTO audit_logs (user_id, action, details) VALUES (?, ?, ?)');
    auditStmt.run(null, 'CONTACT_SUBMIT', `Inquiry received from ${email.trim()} regarding "${subject.trim().substring(0, 30)}"`);

    return res.status(201).json({
      success: true,
      message: 'Your message has been received by the AKASHA engineering team. We will get back to you shortly.'
    });
  } catch (err) {
    console.error('Contact error:', err);
    return res.status(500).json({ success: false, error: 'Failed to process inquiry. Please try again later.' });
  }
});

// ==========================================
// 3. DOWNLOAD TRACKING & TELEMETRY
// ==========================================

router.post('/download/track', optionalAuth, (req, res) => {
  try {
    const { platform = 'windows_installer', version = '0.1.0' } = req.body;
    const userId = req.user ? req.user.id : null;
    const clientIp = req.headers['x-forwarded-for'] || req.socket.remoteAddress || '127.0.0.1';

    const insertStmt = db.prepare(`
      INSERT INTO download_logs (user_id, platform, version, ip_address, downloaded_at)
      VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)
    `);
    insertStmt.run(userId, String(platform), String(version), String(clientIp));

    // Calculate updated total
    const countRow = db.prepare('SELECT COUNT(*) as total FROM download_logs').get();

    return res.json({
      success: true,
      totalDownloads: countRow.total,
      platform,
      version,
      downloadUrl: platform === 'portable_zip' 
        ? '#portable-archive-ready' 
        : platform === 'models_bundle' 
          ? '#models-bundle-ready' 
          : '#windows-installer-ready'
    });
  } catch (err) {
    console.error('Download track error:', err);
    return res.status(500).json({ success: false, error: 'Failed to register download event.' });
  }
});

router.get('/download/stats', (req, res) => {
  try {
    const totalRow = db.prepare('SELECT COUNT(*) as total FROM download_logs').get();
    const byPlatformRows = db.prepare(`
      SELECT platform, COUNT(*) as count 
      FROM download_logs 
      GROUP BY platform
    `).all();

    return res.json({
      success: true,
      totalDownloads: totalRow.total,
      breakdown: byPlatformRows
    });
  } catch (err) {
    console.error('Download stats error:', err);
    return res.status(500).json({ success: false, error: 'Failed to retrieve stats.' });
  }
});

// ==========================================
// 4. ADMIN PANEL MANAGEMENT SUITE
// ==========================================

router.get('/admin/overview', requireAdmin, (req, res) => {
  try {
    const totalUsers = db.prepare('SELECT COUNT(*) as count FROM users').get().count;
    const activeUsers = db.prepare("SELECT COUNT(*) as count FROM users WHERE status = 'active'").get().count;
    const totalDownloads = db.prepare('SELECT COUNT(*) as count FROM download_logs').get().count;
    const newMessages = db.prepare("SELECT COUNT(*) as count FROM contact_messages WHERE status = 'new'").get().count;
    const totalMessages = db.prepare('SELECT COUNT(*) as count FROM contact_messages').get().count;

    const recentUsers = db.prepare(`
      SELECT id, name, email, role, status, created_at, last_login 
      FROM users 
      ORDER BY id DESC 
      LIMIT 5
    `).all();

    const recentLogs = db.prepare(`
      SELECT a.id, a.action, a.details, a.created_at, u.name as user_name, u.email as user_email
      FROM audit_logs a
      LEFT JOIN users u ON a.user_id = u.id
      ORDER BY a.id DESC
      LIMIT 10
    `).all();

    const platformStats = db.prepare(`
      SELECT platform, COUNT(*) as count
      FROM download_logs
      GROUP BY platform
    `).all();

    const systemInfo = {
      platform: os.platform(),
      release: os.release(),
      uptimeHours: (os.uptime() / 3600).toFixed(1),
      freeMemMB: Math.round(os.freemem() / (1024 * 1024)),
      totalMemMB: Math.round(os.totalmem() / (1024 * 1024)),
      nodeVersion: process.version,
      akashaVersion: '0.1.0 Local Core'
    };

    return res.json({
      success: true,
      stats: {
        totalUsers,
        activeUsers,
        totalDownloads,
        newMessages,
        totalMessages
      },
      recentUsers,
      recentLogs,
      platformStats,
      systemInfo
    });
  } catch (err) {
    console.error('Admin overview error:', err);
    return res.status(500).json({ success: false, error: 'Failed to generate admin overview.' });
  }
});

router.get('/admin/users', requireAdmin, (req, res) => {
  try {
    const { q, role, status } = req.query;
    let query = 'SELECT id, name, email, role, status, last_login, created_at FROM users WHERE 1=1';
    const params = [];

    if (q) {
      query += ' AND (name LIKE ? OR email LIKE ?)';
      params.push(`%${q}%`, `%${q}%`);
    }

    if (role) {
      query += ' AND role = ?';
      params.push(role);
    }

    if (status) {
      query += ' AND status = ?';
      params.push(status);
    }

    query += ' ORDER BY id DESC';

    const users = db.prepare(query).all(...params);
    return res.json({ success: true, users });
  } catch (err) {
    console.error('Admin list users error:', err);
    return res.status(500).json({ success: false, error: 'Failed to retrieve users.' });
  }
});

router.post('/admin/users/:id/status', requireAdmin, (req, res) => {
  try {
    const targetUserId = parseInt(req.params.id, 10);
    const { status } = req.body;

    if (!['active', 'suspended'].includes(status)) {
      return res.status(400).json({ success: false, error: 'Status must be active or suspended.' });
    }

    if (targetUserId === req.user.id) {
      return res.status(400).json({ success: false, error: 'You cannot change your own account status.' });
    }

    const checkStmt = db.prepare('SELECT email FROM users WHERE id = ?');
    const targetUser = checkStmt.get(targetUserId);
    if (!targetUser) {
      return res.status(404).json({ success: false, error: 'User not found.' });
    }

    db.prepare('UPDATE users SET status = ? WHERE id = ?').run(status, targetUserId);

    // Audit log
    db.prepare('INSERT INTO audit_logs (user_id, action, details) VALUES (?, ?, ?)')
      .run(req.user.id, 'USER_STATUS_CHANGE', `Changed user #${targetUserId} (${targetUser.email}) status to ${status}`);

    return res.json({ success: true, message: `User status changed to ${status}.` });
  } catch (err) {
    console.error('Admin update user status error:', err);
    return res.status(500).json({ success: false, error: 'Failed to update user status.' });
  }
});

router.post('/admin/users/:id/role', requireAdmin, (req, res) => {
  try {
    const targetUserId = parseInt(req.params.id, 10);
    const { role } = req.body;

    if (!['admin', 'user'].includes(role)) {
      return res.status(400).json({ success: false, error: 'Role must be admin or user.' });
    }

    if (targetUserId === req.user.id) {
      return res.status(400).json({ success: false, error: 'You cannot alter your own admin privileges.' });
    }

    const checkStmt = db.prepare('SELECT email FROM users WHERE id = ?');
    const targetUser = checkStmt.get(targetUserId);
    if (!targetUser) {
      return res.status(404).json({ success: false, error: 'User not found.' });
    }

    db.prepare('UPDATE users SET role = ? WHERE id = ?').run(role, targetUserId);

    // Audit log
    db.prepare('INSERT INTO audit_logs (user_id, action, details) VALUES (?, ?, ?)')
      .run(req.user.id, 'USER_ROLE_CHANGE', `Assigned role ${role} to user #${targetUserId} (${targetUser.email})`);

    return res.json({ success: true, message: `User role changed to ${role}.` });
  } catch (err) {
    console.error('Admin update user role error:', err);
    return res.status(500).json({ success: false, error: 'Failed to update user role.' });
  }
});

router.delete('/admin/users/:id', requireAdmin, (req, res) => {
  try {
    const targetUserId = parseInt(req.params.id, 10);

    if (targetUserId === req.user.id) {
      return res.status(400).json({ success: false, error: 'Security restriction: You cannot delete your own admin account.' });
    }

    const checkStmt = db.prepare('SELECT email FROM users WHERE id = ?');
    const targetUser = checkStmt.get(targetUserId);
    if (!targetUser) {
      return res.status(404).json({ success: false, error: 'User not found.' });
    }

    db.prepare('DELETE FROM users WHERE id = ?').run(targetUserId);

    // Audit log
    db.prepare('INSERT INTO audit_logs (user_id, action, details) VALUES (?, ?, ?)')
      .run(req.user.id, 'USER_DELETE', `Deleted user account #${targetUserId} (${targetUser.email})`);

    return res.json({ success: true, message: `User ${targetUser.email} permanently removed.` });
  } catch (err) {
    console.error('Admin delete user error:', err);
    return res.status(500).json({ success: false, error: 'Failed to delete user.' });
  }
});

router.get('/admin/messages', requireAdmin, (req, res) => {
  try {
    const messages = db.prepare(`
      SELECT id, name, email, subject, message, status, ip_address, created_at 
      FROM contact_messages 
      ORDER BY id DESC
    `).all();
    return res.json({ success: true, messages });
  } catch (err) {
    console.error('Admin get messages error:', err);
    return res.status(500).json({ success: false, error: 'Failed to fetch messages.' });
  }
});

router.post('/admin/messages/:id/status', requireAdmin, (req, res) => {
  try {
    const messageId = parseInt(req.params.id, 10);
    const { status } = req.body;

    if (!['new', 'reviewed', 'resolved'].includes(status)) {
      return res.status(400).json({ success: false, error: 'Status must be new, reviewed, or resolved.' });
    }

    db.prepare('UPDATE contact_messages SET status = ? WHERE id = ?').run(status, messageId);

    return res.json({ success: true, message: `Inquiry status updated to ${status}.` });
  } catch (err) {
    console.error('Admin update message status error:', err);
    return res.status(500).json({ success: false, error: 'Failed to update message status.' });
  }
});

router.delete('/admin/messages/:id', requireAdmin, (req, res) => {
  try {
    const messageId = parseInt(req.params.id, 10);
    db.prepare('DELETE FROM contact_messages WHERE id = ?').run(messageId);
    return res.json({ success: true, message: 'Message deleted successfully.' });
  } catch (err) {
    console.error('Admin delete message error:', err);
    return res.status(500).json({ success: false, error: 'Failed to delete message.' });
  }
});

router.get('/admin/audit-logs', requireAdmin, (req, res) => {
  try {
    const logs = db.prepare(`
      SELECT a.id, a.action, a.details, a.created_at, u.name as user_name, u.email as user_email
      FROM audit_logs a
      LEFT JOIN users u ON a.user_id = u.id
      ORDER BY a.id DESC
      LIMIT 100
    `).all();
    return res.json({ success: true, logs });
  } catch (err) {
    console.error('Admin get audit logs error:', err);
    return res.status(500).json({ success: false, error: 'Failed to fetch audit logs.' });
  }
});

module.exports = router;
