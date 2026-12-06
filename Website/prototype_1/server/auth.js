const jwt = require('jsonwebtoken');
const { db } = require('./db');
const { JWT_SECRET } = require('./config'); // env / .env, else a per-install random key
const TOKEN_EXPIRY = '7d';

function generateToken(user) {
  return jwt.sign(
    {
      id: user.id,
      name: user.name,
      email: user.email,
      role: user.role
    },
    JWT_SECRET,
    { expiresIn: TOKEN_EXPIRY }
  );
}

function verifyToken(token) {
  try {
    return jwt.verify(token, JWT_SECRET);
  } catch (err) {
    return null;
  }
}

function extractToken(req) {
  if (req.cookies && req.cookies.akasha_token) {
    return req.cookies.akasha_token;
  }
  const authHeader = req.headers.authorization;
  if (authHeader && authHeader.startsWith('Bearer ')) {
    return authHeader.substring(7).trim();
  }
  return null;
}

function requireAuth(req, res, next) {
  const token = extractToken(req);
  if (!token) {
    return res.status(401).json({ success: false, error: 'Authentication required. Please sign in.' });
  }

  const decoded = verifyToken(token);
  if (!decoded) {
    return res.status(401).json({ success: false, error: 'Invalid or expired session. Please sign in again.' });
  }

  // Verify user still exists in database and is active
  const stmt = db.prepare('SELECT id, name, email, role, status FROM users WHERE id = ?');
  const user = stmt.get(decoded.id);

  if (!user) {
    return res.status(401).json({ success: false, error: 'User account no longer exists.' });
  }

  if (user.status !== 'active') {
    return res.status(403).json({ success: false, error: 'Your account has been suspended. Please contact administrator.' });
  }

  req.user = user;
  next();
}

function requireAdmin(req, res, next) {
  requireAuth(req, res, () => {
    if (req.user.role !== 'admin') {
      return res.status(403).json({ success: false, error: 'Access denied. Administrator privileges required.' });
    }
    next();
  });
}

function optionalAuth(req, res, next) {
  const token = extractToken(req);
  if (token) {
    const decoded = verifyToken(token);
    if (decoded) {
      const stmt = db.prepare('SELECT id, name, email, role, status FROM users WHERE id = ?');
      const user = stmt.get(decoded.id);
      if (user && user.status === 'active') {
        req.user = user;
      }
    }
  }
  next();
}

module.exports = {
  generateToken,
  verifyToken,
  requireAuth,
  requireAdmin,
  optionalAuth
};
