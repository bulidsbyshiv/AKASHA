const { app, BrowserWindow, Tray, Menu, nativeImage, shell, ipcMain } = require('electron');
const path  = require('path');
const http  = require('http');
const https = require('https');

let mainWindow = null;
let tray       = null;
let apiReady   = false;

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
  mainWindow = new BrowserWindow({
    width:           420,
    height:          820,
    minWidth:        360,
    minHeight:       600,
    maxWidth:        540,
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
    },
    show: false,
  });

  // Load the AKASHA PWA UI
  mainWindow.loadFile(path.join(__dirname, 'ui', 'index.html'));

  // Show when ready
  mainWindow.once('ready-to-show', () => {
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
      { label: 'Open', click: () => { if (mainWindow) mainWindow.show(); else createWindow(); } },
      { label: 'Check API status', click: checkAndNotify },
      { type: 'separator' },
      { label: 'Quit', click: () => app.quit() },
    ]);
    tray.setContextMenu(menu);
    tray.on('double-click', () => { if (mainWindow) mainWindow.show(); });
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
