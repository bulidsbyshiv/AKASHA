const { DatabaseSync } = require('node:sqlite');
const path = require('node:path');
const fs = require('node:fs');
const bcrypt = require('bcryptjs');
const {
  DATA_DIR, ADMIN_EMAIL, ADMIN_PASSWORD, DEMO_USER_EMAIL, DEMO_USER_PASSWORD,
  seedPassword, saveGeneratedCredentials
} = require('./config');

// Ensure data directory exists
const dataDir = DATA_DIR;
if (!fs.existsSync(dataDir)) {
  fs.mkdirSync(dataDir, { recursive: true });
}

const dbPath = path.join(dataDir, 'akasha_portal.db');
const db = new DatabaseSync(dbPath);

// Enable WAL mode and foreign keys for performance and integrity
db.exec('PRAGMA journal_mode = WAL;');
db.exec('PRAGMA foreign_keys = ON;');

// Initialize Tables
function initDatabase() {
  db.exec(`
    CREATE TABLE IF NOT EXISTS users (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      name TEXT NOT NULL,
      email TEXT NOT NULL UNIQUE COLLATE NOCASE,
      password_hash TEXT NOT NULL,
      role TEXT NOT NULL DEFAULT 'user',
      status TEXT NOT NULL DEFAULT 'active',
      last_login DATETIME,
      created_at DATETIME DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS contact_messages (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      name TEXT NOT NULL,
      email TEXT NOT NULL,
      subject TEXT NOT NULL,
      message TEXT NOT NULL,
      status TEXT NOT NULL DEFAULT 'new',
      ip_address TEXT,
      created_at DATETIME DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS download_logs (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      user_id INTEGER,
      platform TEXT NOT NULL,
      version TEXT NOT NULL DEFAULT '0.1.0',
      ip_address TEXT,
      downloaded_at DATETIME DEFAULT CURRENT_TIMESTAMP,
      FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
    );

    CREATE TABLE IF NOT EXISTS audit_logs (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      user_id INTEGER,
      action TEXT NOT NULL,
      details TEXT,
      created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
      FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
    );
  `);

  // Seed default admin and initial sample metrics if not seeded
  seedInitialData();
}

// ADMIN_PASSWORD / DEMO_USER_PASSWORD set in the environment replace the stored password
// of an existing account, so a password can be rotated without wiping the database.
function syncAccountPasswords() {
  const find = db.prepare('SELECT id, password_hash FROM users WHERE email = ?');
  const update = db.prepare('UPDATE users SET password_hash = ? WHERE id = ?');
  const audit = db.prepare('INSERT INTO audit_logs (user_id, action, details) VALUES (?, ?, ?)');
  for (const [email, password] of [[ADMIN_EMAIL, ADMIN_PASSWORD], [DEMO_USER_EMAIL, DEMO_USER_PASSWORD]]) {
    if (!password) continue;
    const row = find.get(email);
    if (row && !bcrypt.compareSync(password, row.password_hash)) {
      update.run(bcrypt.hashSync(password, bcrypt.genSaltSync(10)), row.id);
      audit.run(row.id, 'PASSWORD_ROTATED', 'Password updated from server environment');
      console.log(`[config] Password for ${email} updated from the environment.`);
    }
  }
}

function seedInitialData() {
  syncAccountPasswords();
  const checkAdmin = db.prepare('SELECT id FROM users WHERE email = ?');
  const existingAdmin = checkAdmin.get(ADMIN_EMAIL);

  if (!existingAdmin) {
    const generated = [];
    const salt = bcrypt.genSaltSync(10);
    const adminHash = bcrypt.hashSync(seedPassword(ADMIN_PASSWORD, 'Administrator', ADMIN_EMAIL, generated), salt);

    const insertUser = db.prepare(`
      INSERT INTO users (name, email, password_hash, role, status, created_at)
      VALUES (?, ?, ?, ?, 'active', CURRENT_TIMESTAMP)
    `);
    const adminResult = insertUser.run('System Administrator', ADMIN_EMAIL, adminHash, 'admin');

    // Seed a standard demo user as well
    if (!checkAdmin.get(DEMO_USER_EMAIL)) {
      const userHash = bcrypt.hashSync(seedPassword(DEMO_USER_PASSWORD, 'Demo user', DEMO_USER_EMAIL, generated), salt);
      insertUser.run('Shivansh Researcher', DEMO_USER_EMAIL, userHash, 'user');
    }
    saveGeneratedCredentials(generated);

    // Initial audit log
    const insertAudit = db.prepare(`
      INSERT INTO audit_logs (user_id, action, details)
      VALUES (?, ?, ?)
    `);
    insertAudit.run(Number(adminResult.lastInsertRowid), 'SYSTEM_INIT', 'AKASHA database initialized and default admin provisioned');

    // Seed initial download activity baseline
    const insertDownload = db.prepare(`
      INSERT INTO download_logs (user_id, platform, version, ip_address, downloaded_at)
      VALUES (?, ?, ?, ?, datetime('now', ?))
    `);
    insertDownload.run(null, 'windows_installer', '0.1.0', '127.0.0.1', '-3 days');
    insertDownload.run(null, 'windows_installer', '0.1.0', '192.168.1.14', '-2 days');
    insertDownload.run(null, 'portable_zip', '0.1.0', '10.0.0.4', '-1 days');
    insertDownload.run(null, 'models_bundle', '0.1.0', '172.16.0.8', '-12 hours');
    insertDownload.run(null, 'windows_installer', '0.1.0', '127.0.0.1', '-2 hours');

    // Seed initial welcome contact inquiry
    const insertContact = db.prepare(`
      INSERT INTO contact_messages (name, email, subject, message, status, ip_address)
      VALUES (?, ?, ?, ?, ?, ?)
    `);
    insertContact.run(
      'Dr. Rajesh Verma',
      'rverma.lab@iit.ac.in',
      'Offline Air-Gapped Deployment Inquiry',
      'We tested AKASHA on our lab workstation with Nvidia RTX 4090. The local Moondream screen inspection and zero cloud transmission are precisely what our air-gapped lab requires. Inquiring about enterprise batch provisioning.',
      'new',
      '127.0.0.1'
    );
  }
}

// Initialize on require
initDatabase();

module.exports = {
  db
};
