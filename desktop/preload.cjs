const { contextBridge, ipcRenderer, webUtils } = require('electron');

contextBridge.exposeInMainWorld(
  'studio',
  Object.freeze({
    call: (method, params = {}) => ipcRenderer.invoke('studio:call', method, params),
    // One call to kakunouko. `call` is a number of the page's choice; it names the call for progress and cancel.
    kit: async (call, method, params, onProgress) => {
      const listen = (_evt, id, step) => id === call && onProgress(step);
      ipcRenderer.on('studio:kitProgress', listen);
      try {
        return await ipcRenderer.invoke('studio:kit', call, method, params);
      } finally {
        ipcRenderer.off('studio:kitProgress', listen);
      }
    },
    kitCancel: call => ipcRenderer.send('studio:kitCancel', call),
    stream: async (call, method, params, onProgress) => {
      const listen = (_evt, id, step) => id === call && onProgress?.(step);
      ipcRenderer.on('studio:streamProgress', listen);
      try {
        return await ipcRenderer.invoke('studio:stream', call, method, params);
      } finally {
        ipcRenderer.off('studio:streamProgress', listen);
      }
    },
    streamCancel: call => ipcRenderer.send('studio:streamCancel', call),
    choose: kind => ipcRenderer.invoke('studio:choose', kind),
    saveAs: options => ipcRenderer.invoke('studio:saveAs', options),
    reveal: target => ipcRenderer.invoke('studio:reveal', target),
    openExternal: url => ipcRenderer.invoke('studio:openExternal', url),
    openSlassgear: pathSuffix => ipcRenderer.invoke('studio:openSlassgear', pathSuffix),
    getDroppedFilePath: file => {
      try {
        return webUtils.getPathForFile(file);
      } catch {
        return '';
      }
    },
  })
);
