const { app, BrowserWindow, Tray, Menu, nativeImage, shell, ipcMain, screen } = require('electron');
const path         = require('path');
const http         = require('http');
const https        = require('https');
const { spawn }    = require('child_process');
const fs           = require('fs');


// ── Fix DPI / High-DPI scaling on Windows laptops ─────────────────────────
app.commandLine.appendSwitch('high-dpi-support', '1');
app.commandLine.appendSwitch('force-device-scale-factor', '1');

let mainWindow     = null;
let gestureWindow  = null;
let gestureProcess = null;   // Python gesture_server.py child process
let tray           = null;
let apiReady       = false;

// Selected media devices (persisted in memory; UI stores in localStorage)
let selectedCameraIndex = -1;   // -1 = auto
let selectedMicDeviceId = '';   // '' = default


// ── Check if FastAPI backend is running ────────────────────────────────
function checkAPI(url, cb) {
  try {
    const mod = url.startsWith('https') ? https : http;
    const req = mod.get(url + '/health', { timeout: 3000 }, res => {
      cb(res.statusCode === 200);
    });
    req.on('error', () => cb(false));
    req.on('timeout', () => { req.destroy(); cb(false); });
  } catch { cb(false); }
}

// ── Create main window ─────────────────────────────────────────────────
function createWindow() {
  // Get primary display dimensions for responsive sizing
  const { width: screenW, height: screenH } = screen.getPrimaryDisplay().workAreaSize;

  // Default desktop dimensions when un-maximized
  const winW = Math.min(1200, Math.round(screenW * 0.85));
  const winH = Math.min(800, Math.round(screenH * 0.85));

  mainWindow = new BrowserWindow({
    width:           winW,
    height:          winH,
    minWidth:        360,
    minHeight:       600,
    resizable:       true,
    center:          true,
    title:           'AKASHA — आकाश',
    backgroundColor: '#080810',
    titleBarStyle:   process.platform === 'darwin' ? 'hiddenInset' : 'default',
    frame:           process.platform !== 'darwin',
    icon:            path.join(__dirname, 'assets', 'icon.png'),
    webPreferences: {
      nodeIntegration:     false,
      contextIsolation:    true,
      preload:             path.join(__dirname, 'preload.js'),
      webSecurity:         false,
      zoomFactor:          1.0,
    },
    show: false,
  });

  // Load the AKASHA PWA UI
  mainWindow.loadFile(path.join(__dirname, 'ui', 'index.html'));

  // Show when ready — maximize to open in full screen
  mainWindow.once('ready-to-show', () => {
    mainWindow.maximize();
    mainWindow.show();
  });

  // Open external links in browser
  mainWindow.webContents.setWindowOpenHandler(({ url }) => {
    shell.openExternal(url);
    return { action: 'deny' };
  });

  mainWindow.on('closed', () => { mainWindow = null; });
}

// ── Tray icon ──────────────────────────────────────────────────────────
function createTray() {
  try {
    const iconPath = path.join(__dirname, 'assets', 'tray.png');
    const icon     = nativeImage.createFromPath(iconPath);
    tray           = new Tray(icon.isEmpty() ? nativeImage.createEmpty() : icon);
    tray.setToolTip('AKASHA — आकाश');

    const menu = Menu.buildFromTemplate([
      { label: 'AKASHA — आकाश', enabled: false },
      { type: 'separator' },
      { label: 'Open', click: () => { if (mainWindow) { mainWindow.show(); mainWindow.maximize(); } else createWindow(); } },
      { label: 'Check API status', click: checkAndNotify },
      { type: 'separator' },
      { label: 'Quit', click: () => app.quit() },
    ]);
    tray.setContextMenu(menu);
    tray.on('double-click', () => { if (mainWindow) { mainWindow.show(); mainWindow.maximize(); } });
  } catch (e) {
    console.log('Tray not available:', e.message);
  }
}

function checkAndNotify() {
  checkAPI('http://127.0.0.1:8000', ok => {
    if (mainWindow) {
      mainWindow.webContents.send('api-status', ok);
    }
  });
}

// ── App lifecycle ──────────────────────────────────────────────────────
app.whenReady().then(() => {
  createWindow();
  createTray();
});

app.on('window-all-closed', () => {
  if (process.platform !== 'darwin') app.quit();
});

app.on('activate', () => {
  if (BrowserWindow.getAllWindows().length === 0) createWindow();
});

// ── IPC handlers ───────────────────────────────────────────────────────
ipcMain.handle('get-version', () => app.getVersion());
ipcMain.handle('open-external', (_, url) => shell.openExternal(url));

// ── Gesture Panel Window ──────────────────────────────────────────────
function openGesturePanel() {
  if (gestureWindow && !gestureWindow.isDestroyed()) {
    gestureWindow.focus();
    return;
  }

  const { width: sw, height: sh } = screen.getPrimaryDisplay().workAreaSize;
  const gw = Math.min(900, Math.round(sw * 0.62));
  const gh = Math.min(540, Math.round(sh * 0.60));

  gestureWindow = new BrowserWindow({
    width:           gw,
    height:          gh,
    minWidth:        720,
    minHeight:       420,
    resizable:       true,
    center:          true,
    title:           'AKASHA — Gesture Control',
    backgroundColor: '#080810',
    titleBarStyle:   process.platform === 'darwin' ? 'hiddenInset' : 'default',
    frame:           process.platform !== 'darwin',
    parent:          mainWindow,
    webPreferences: {
      nodeIntegration:  false,
      contextIsolation: true,
      webSecurity:      false,
      preload:          path.join(__dirname, 'preload.js'),   // ← was missing!
    },
    show: false,
  });

  gestureWindow.loadFile(path.join(__dirname, 'ui', 'gesture_panel.html'));
  gestureWindow.once('ready-to-show', () => gestureWindow.show());
  gestureWindow.on('closed', () => {
    gestureWindow = null;
    // If window closed while camera was running, stop the process
    stopGestureServer();
  });
}

ipcMain.handle('open-gesture-panel', () => openGesturePanel());

// ── Gesture Server Process ──────────────────────────────────────────
function findPython() {
  // Resolve project root relative to this file (akasha_electron/main.js → ../)
  const projectRoot = path.join(__dirname, '..');
  const candidates = [
    path.join(projectRoot, '.venv', 'Scripts', 'python.exe'),  // Windows venv
    path.join(projectRoot, '.venv', 'bin', 'python'),           // Unix venv
    'python',                                                     // system PATH
  ];
  for (const p of candidates) {
    if (p === 'python' || fs.existsSync(p)) return p;
  }
  return 'python';
}

// v2.5: the main window has its own gesture switch, so camera events go to both windows.
function sendGesture(channel, ...args) {
  for (const w of [mainWindow, gestureWindow]) {
    if (w && !w.isDestroyed()) w.webContents.send(channel, ...args);
  }
}

function startGestureServer(cameraIndex = -1) {
  if (gestureProcess) return;   // already running

  selectedCameraIndex = cameraIndex;
  const python = findPython();
  const script = path.join(__dirname, '..', 'akasha_core', 'gesture', 'gesture_server.py');

  // Build argv — append --camera N when user has picked a device
  const args = [script];
  if (cameraIndex >= 0) args.push('--camera', String(cameraIndex));

  console.log('[gesture] starting:', python, ...args);

  gestureProcess = spawn(python, args, {
    stdio: ['ignore', 'pipe', 'pipe'],
    // Ensure Python output isn't buffered
    env: { ...process.env, PYTHONUNBUFFERED: '1', PYTHONIOENCODING: 'utf-8' },
  });

  // Watch stdout for [READY] signal from gesture_server.py
  let readySent = false;
  gestureProcess.stdout.on('data', chunk => {
    const text = chunk.toString();
    console.log('[gesture-py]', text.trim());

    if (!readySent && text.includes('[READY]')) {
      readySent = true;
      // Tell the UI it can now open the WebSocket
      sendGesture('gesture-server-ready');
    }
  });

  gestureProcess.stderr.on('data', chunk => {
    const text = chunk.toString().trim();
    // MediaPipe logs a lot to stderr — only show MISSING / ERROR lines
    if (text.includes('MISSING') || text.includes('ERROR') || text.includes('Error')) {
      console.error('[gesture-py ERR]', text);
      sendGesture('gesture-error', text);
    }
  });

  gestureProcess.on('close', code => {
    console.log(`[gesture] process exited (${code})`);
    gestureProcess = null;
    sendGesture('gesture-camera-status', false);
  });
}

const { execSync } = require('child_process');

function stopGestureServer() {
  if (!gestureProcess) return;
  const pid = gestureProcess.pid;
  console.log(`[gesture] stopping pid ${pid}`);
  if (process.platform === 'win32') {
    try {
      // /t kills the whole process tree (Python + any children)
      // /f forces immediate termination
      execSync(`taskkill /pid ${pid} /t /f`, { timeout: 3000 });
    } catch (e) {
      // process may have already ended — that's fine
      console.log('[gesture] taskkill:', e.message);
    }
  } else {
    try { gestureProcess.kill('SIGTERM'); } catch (e) {}
    // Give it 1s to clean up, then force kill
    setTimeout(() => {
      if (gestureProcess) {
        try { gestureProcess.kill('SIGKILL'); } catch (e) {}
      }
    }, 1000);
  }
  gestureProcess = null;
}

// Toggle camera on/off — called by the 📷 button in gesture_panel.html
// opts: { cameraIndex?: number }  (optional, from device picker)
// opts.on: true / false switches explicitly (main window); without it, it toggles (gesture panel).
ipcMain.handle('toggle-gesture-camera', (_, opts = {}) => {
  opts = opts || {};
  if (opts.on === true && gestureProcess) return { running: true };
  if (opts.on === false && !gestureProcess) return { running: false };
  if (gestureProcess) {
    stopGestureServer();
    return { running: false };
  } else {
    const idx = (opts && typeof opts.cameraIndex === 'number') ? opts.cameraIndex : selectedCameraIndex;
    startGestureServer(idx);
    return { running: true };
  }
});

// Save device selection from the UI picker (persists in main process memory)
ipcMain.handle('save-device-selection', (_, { cameraIndex, micDeviceId }) => {
  if (typeof cameraIndex === 'number') selectedCameraIndex = cameraIndex;
  if (typeof micDeviceId === 'string') selectedMicDeviceId = micDeviceId;
  console.log('[device] camera index:', selectedCameraIndex, '| mic:', selectedMicDeviceId || '(default)');
  return { ok: true };
});

// Return current device selection to renderer
ipcMain.handle('get-device-selection', () => ({
  cameraIndex: selectedCameraIndex,
  micDeviceId: selectedMicDeviceId,
}));

// Query current camera state
ipcMain.handle('gesture-camera-state', () => ({
  running: gestureProcess !== null,
}));

// Kill gesture server when app quits
app.on('before-quit', () => stopGestureServer());
