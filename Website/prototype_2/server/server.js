const express = require('express');
const path = require('node:path');
const helmet = require('helmet');
const cors = require('cors');
const cookieParser = require('cookie-parser');
const rateLimit = require('express-rate-limit');

require('./db');
const { ADMIN_EMAIL, CREDENTIALS_FILE } = require('./config');
const apiRoutes = require('./api');

const app = express();
const PORT = process.env.PORT || 3001;

// Security Middleware: Helmet configured for local HTTP integrity
app.use(
  helmet({
    contentSecurityPolicy: false,
    crossOriginEmbedderPolicy: false,
    crossOriginOpenerPolicy: false,
    crossOriginResourcePolicy: false,
    hsts: false
  })
);

app.use(cors());
app.use(cookieParser());
app.use(express.json({ limit: '1mb' }));
app.use(express.urlencoded({ extended: true, limit: '1mb' }));

// Rate Limiters
const generalLimiter = rateLimit({
  windowMs: 15 * 60 * 1000,
  max: 600,
  standardHeaders: true,
  legacyHeaders: false
});
app.use(generalLimiter);

const authLimiter = rateLimit({
  windowMs: 15 * 60 * 1000,
  max: 60,
  standardHeaders: true,
  legacyHeaders: false,
  message: { success: false, error: 'Too many authentication attempts. Please wait 15 minutes.' }
});
app.use('/api/auth', authLimiter);
app.use('/api/contact', authLimiter);

// Mount API
app.use('/api', apiRoutes);

// Static assets
const publicDir = path.join(__dirname, '..', 'public');
app.use(express.static(publicDir));

// Fallback for SPA routing
app.get('*', (req, res) => {
  if (req.path.startsWith('/api')) {
    return res.status(404).json({ success: false, error: 'API route not found.' });
  }
  res.sendFile(path.join(publicDir, 'index.html'));
});

// Error handling middleware
app.use((err, req, res, next) => {
  console.error('Server error:', err);
  res.status(500).json({ success: false, error: 'Internal server error occurred.' });
});

if (require.main === module) {
  app.listen(PORT, () => {
    console.log(`\n======================================================`);
    console.log(`  AKASHA Autonomous AI OS [Prototype 2 - Industrial Core]`);
    console.log(`  Server live at: http://localhost:${PORT}`);
    console.log(`  Admin login: ${ADMIN_EMAIL} (password: ADMIN_PASSWORD in .env,`);
    console.log(`               or ${CREDENTIALS_FILE} after the first start)`);
    console.log(`  Database Engine: node:sqlite (WAL mode enabled)`);
    console.log(`======================================================\n`);
  });
}

module.exports = app;
