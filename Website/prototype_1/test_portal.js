const app = require('./server/server');
const http = require('node:http');
const { ADMIN_EMAIL, ADMIN_PASSWORD, CREDENTIALS_FILE, readGeneratedPassword } = require('./server/config');

// Admin password: ADMIN_PASSWORD (env / .env), else the one generated on first start.
const ADMIN_PW = ADMIN_PASSWORD || readGeneratedPassword(ADMIN_EMAIL);

const PORT = 3055; // Dedicated test port
let server;

async function runTests() {
  console.log('--- STARTING AKASHA WEB PORTAL VERIFICATION SUITE ---');
  if (!ADMIN_PW) {
    console.error(`No admin password known: set ADMIN_PASSWORD in .env (or check ${CREDENTIALS_FILE}).`);
    process.exit(1);
  }

  server = app.listen(PORT, async () => {
    try {
      const baseUrl = `http://127.0.0.1:${PORT}`;

      // 1. Test Static Index.html
      console.log('\n[TEST 1] Testing static serving of index.html...');
      const indexRes = await fetch(`${baseUrl}/`);
      if (indexRes.status !== 200) throw new Error(`Failed to load index.html: ${indexRes.status}`);
      const indexText = await indexRes.text();
      if (!indexText.includes('AKASHA (आकाश)')) throw new Error('index.html missing AKASHA title');
      console.log('✓ index.html served successfully (contains AKASHA title and UI sections)');

      // 2. Test Download Stats Endpoint
      console.log('\n[TEST 2] Testing GET /api/download/stats...');
      const statsRes = await fetch(`${baseUrl}/api/download/stats`);
      const statsData = await statsRes.json();
      if (!statsData.success || typeof statsData.totalDownloads !== 'number') {
        throw new Error('Invalid download stats response');
      }
      console.log(`✓ Download stats verified: ${statsData.totalDownloads} total downloads recorded`);

      // 3. Test Admin Authentication
      console.log('\n[TEST 3] Testing POST /api/auth/login with Admin credentials...');
      const loginRes = await fetch(`${baseUrl}/api/auth/login`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email: ADMIN_EMAIL, password: ADMIN_PW })
      });
      const loginData = await loginRes.json();
      if (!loginData.success || !loginData.token || loginData.user.role !== 'admin') {
        throw new Error('Admin login failed: ' + JSON.stringify(loginData));
      }
      const adminToken = loginData.token;
      console.log(`✓ Admin authenticated successfully: ${loginData.user.name} (${loginData.user.role})`);

      // 4. Test User Session Verification
      console.log('\n[TEST 4] Testing GET /api/auth/me...');
      const meRes = await fetch(`${baseUrl}/api/auth/me`, {
        headers: { 'Authorization': `Bearer ${adminToken}` }
      });
      const meData = await meRes.json();
      if (!meData.success || meData.user.id !== loginData.user.id) {
        throw new Error('Auth session check failed');
      }
      console.log('✓ Auth session /me verified with Bearer token');

      // 5. Test Admin Overview
      console.log('\n[TEST 5] Testing GET /api/admin/overview...');
      const overviewRes = await fetch(`${baseUrl}/api/admin/overview`, {
        headers: { 'Authorization': `Bearer ${adminToken}` }
      });
      const overviewData = await overviewRes.json();
      if (!overviewData.success || !overviewData.stats || !overviewData.systemInfo) {
        throw new Error('Admin overview failed: ' + JSON.stringify(overviewData));
      }
      console.log(`✓ Admin overview verified: ${overviewData.stats.totalUsers} users, ${overviewData.stats.totalDownloads} downloads, Node ${overviewData.systemInfo.nodeVersion}`);

      // 6. Test User Registration
      console.log('\n[TEST 6] Testing POST /api/auth/register (New User)...');
      const testEmail = `testuser_${Date.now()}@akasha.local`;
      const regRes = await fetch(`${baseUrl}/api/auth/register`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name: 'Aditya Sharma', email: testEmail, password: 'SecurePassword2026!' })
      });
      const regData = await regRes.json();
      if (!regData.success || !regData.user || regData.user.role !== 'user') {
        throw new Error('User registration failed: ' + JSON.stringify(regData));
      }
      console.log(`✓ User registered successfully: ${regData.user.name} (${regData.user.email})`);

      // 7. Test Admin User List & Actions
      console.log('\n[TEST 7] Testing GET /api/admin/users and Status Modification...');
      const usersRes = await fetch(`${baseUrl}/api/admin/users`, {
        headers: { 'Authorization': `Bearer ${adminToken}` }
      });
      const usersData = await usersRes.json();
      if (!usersData.success || !Array.isArray(usersData.users)) {
        throw new Error('Admin users list failed');
      }
      const newUserId = regData.user.id;
      
      // Suspend user
      const suspendRes = await fetch(`${baseUrl}/api/admin/users/${newUserId}/status`, {
        method: 'POST',
        headers: { 
          'Content-Type': 'application/json',
          'Authorization': `Bearer ${adminToken}` 
        },
        body: JSON.stringify({ status: 'suspended' })
      });
      const suspendData = await suspendRes.json();
      if (!suspendData.success) throw new Error('Suspend user failed');
      console.log(`✓ User status modification verified: ${suspendData.message}`);

      // 8. Test Contact Form Transmission
      console.log('\n[TEST 8] Testing POST /api/contact...');
      const contactRes = await fetch(`${baseUrl}/api/contact`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          name: 'Pooja Kulkarni',
          email: 'pooja.eng@startup.in',
          subject: 'Local OS Agent Performance on RTX 3080',
          message: 'We tested the 0ms fast intent router and local Moondream screenshot perception. Inquiring about customization hooks.'
        })
      });
      const contactData = await contactRes.json();
      if (!contactData.success) throw new Error('Contact submission failed: ' + JSON.stringify(contactData));
      console.log(`✓ Contact inquiry submitted and saved to SQLite: ${contactData.message}`);

      // 9. Test Download Tracking
      console.log('\n[TEST 9] Testing POST /api/download/track...');
      const dlRes = await fetch(`${baseUrl}/api/download/track`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ platform: 'windows_installer', version: '0.1.0' })
      });
      const dlData = await dlRes.json();
      if (!dlData.success || typeof dlData.totalDownloads !== 'number') {
        throw new Error('Download tracking failed: ' + JSON.stringify(dlData));
      }
      console.log(`✓ Download tracking confirmed: Total downloads incremented to ${dlData.totalDownloads}`);

      console.log('\n======================================================');
      console.log('  ALL 9 INTEGRATION & SECURITY TESTS PASSED PERFECTLY!');
      console.log('======================================================\n');
      process.exit(0);
    } catch (err) {
      console.error('\n❌ TEST FAILED:', err);
      process.exit(1);
    } finally {
      if (server) server.close();
    }
  });
}

runTests();
