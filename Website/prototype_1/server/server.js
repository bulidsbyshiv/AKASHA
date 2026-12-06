const express = require('express');
const path = require('node:path');
const helmet = require('helmet');
const cors = require('cors');
const cookieParser = require('cookie-parser');
const rateLimit = require('express-rate-limit');

// Initialize database
require('./db');
const { ADMIN_EMAIL, CREDENTIALS_FILE } = require('./config');

const apiRoutes = require('./api');

const app = express();
const PORT = process.env.PORT || 3000;

// Security Middleware: Helmet configured for seamless local HTTP and assets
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

// General Rate Limiter
const generalLimiter = rateLimit({
  windowMs: 15 * 60 * 1000, // 15 minutes
  max: 500,
  standardHeaders: true,
  legacyHeaders: false,
  message: { success: false, error: 'Too many requests from this client. Please slow down.' }
});
app.use(generalLimiter);

// Strict Rate Limiter for Authentication and Contact routes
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

// Fallback for SPA navigation
app.get('*', (req, res) => {
  if (req.path.startsWith('/api')) {
    return res.status(404).json({ success: false, error: 'API endpoint not found.' });
  }
  res.sendFile(path.join(publicDir, 'index.html'));
});

// Error handling middleware
app.use((err, req, res, next) => {
  console.error('Unhandled server error:', err);
  res.status(500).json({ success: false, error: 'An unexpected internal server error occurred.' });
});

if (require.main === module) {
  app.listen(PORT, () => {
    console.log(`\n======================================================`);
    console.log(`  AKASHA Autonomous AI OS — Web Portal [Prototype 1]`);
    console.log(`  Server running live at: http://localhost:${PORT}`);
    console.log(`  Admin login: ${ADMIN_EMAIL} (password: ADMIN_PASSWORD in .env,`);
    console.log(`               or ${CREDENTIALS_FILE} after the first start)`);
    console.log(`  Database Engine: node:sqlite (WAL mode enabled)`);
    console.log(`======================================================\n`);
  });
}

module.exports = app;
