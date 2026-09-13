const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('electron', {
  getVersion:            () => ipcRenderer.invoke('get-version'),
  openExternal:          (url) => ipcRenderer.invoke('open-external', url),
  openGesturePanel:      () => ipcRenderer.invoke('open-gesture-panel'),

  // Gesture camera control
  // opts: { cameraIndex?: number }
  toggleGestureCamera:   (opts) => ipcRenderer.invoke('toggle-gesture-camera', opts),
  getGestureCameraState: () => ipcRenderer.invoke('gesture-camera-state'),

  // Device selection (camera + mic picker)
  saveDeviceSelection:   (sel) => ipcRenderer.invoke('save-device-selection', sel),
  getDeviceSelection:    () => ipcRenderer.invoke('get-device-selection'),

  // Push events from main → UI
  onGestureCameraStatus: (cb) => ipcRenderer.on('gesture-camera-status', (_, active) => cb(active)),
  onGestureServerReady:  (cb) => ipcRenderer.on('gesture-server-ready',  ()           => cb()),
  onGestureError:        (cb) => ipcRenderer.on('gesture-error',          (_, msg)    => cb(msg)),
});
