// Credentials and secrets come from the environment (or a local, git-ignored `.env` file),
// never from source code. Copy `.env.example` to `.env` to set them.
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');

const ROOT = path.join(__dirname, '..');
const ENV_FILE = path.join(ROOT, '.env');
if (fs.existsSync(ENV_FILE)) {
  process.loadEnvFile(ENV_FILE); // Node >= 20.12; real environment variables still win
}

// PORTAL_DATA_DIR lets tests run against a throwaway database.
const DATA_DIR = path.resolve(process.env.PORTAL_DATA_DIR || path.join(ROOT, 'data'));
fs.mkdirSync(DATA_DIR, { recursive: true });

const CREDENTIALS_FILE = path.join(DATA_DIR, 'initial_credentials.txt');

function writePrivate(file, text) {
  fs.writeFileSync(file, text, { mode: 0o600 });
}

// JWT signing key: JWT_SECRET from the environment, else a random key generated once per
// install and kept in the data folder (so sign-ins survive restarts).
function loadJwtSecret() {
  if (process.env.JWT_SECRET) return process.env.JWT_SECRET;
  const file = path.join(DATA_DIR, '.jwt_secret');
  if (fs.existsSync(file)) {
    const saved = fs.readFileSync(file, 'utf8').trim();
    if (saved) return saved;
  }
  const secret = crypto.randomBytes(48).toString('hex');
  writePrivate(file, secret + '\n');
  return secret;
}

// Password for a seeded account: the environment value, else a random one that is
// recorded in `generated` so it can be saved and shown once.
function seedPassword(envValue, label, email, generated) {
  if (envValue) return envValue;
  const password = crypto.randomBytes(12).toString('base64url');
  generated.push({ label, email, password });
  return password;
}

function saveGeneratedCredentials(generated) {
  if (!generated.length) return;
  const lines = [
    '# Generated on first start because ADMIN_PASSWORD / DEMO_USER_PASSWORD were not set.',
    '# Keep this file private. Setting those variables later replaces these passwords.',
    ...generated.map(g => `${g.label}: ${g.email} ${g.password}`),
    ''
  ];
  writePrivate(CREDENTIALS_FILE, lines.join('\n'));
  console.log(`\n[config] Generated sign-in passwords for: ${generated.map(g => g.email).join(', ')}`);
  console.log(`[config] They are saved in ${CREDENTIALS_FILE}\n`);
}

// Look up a generated password (used by test_portal.js when ADMIN_PASSWORD is not set).
function readGeneratedPassword(email) {
  if (!fs.existsSync(CREDENTIALS_FILE)) return '';
  for (const line of fs.readFileSync(CREDENTIALS_FILE, 'utf8').split(/\r?\n/)) {
    const m = line.match(/^[^#:][^:]*:\s*(\S+)\s+(\S+)\s*$/);
    if (m && m[1].toLowerCase() === email.toLowerCase()) return m[2];
  }
  return '';
}

module.exports = {
  DATA_DIR,
  CREDENTIALS_FILE,
  JWT_SECRET: loadJwtSecret(),
  ADMIN_EMAIL: process.env.ADMIN_EMAIL || 'admin@akasha.local',
  ADMIN_PASSWORD: process.env.ADMIN_PASSWORD || '',
  DEMO_USER_EMAIL: process.env.DEMO_USER_EMAIL || 'shivansh@akasha.local',
  DEMO_USER_PASSWORD: process.env.DEMO_USER_PASSWORD || '',
  seedPassword,
  saveGeneratedCredentials,
  readGeneratedPassword
};
