const { contextBridge, ipcRenderer, webUtils } = require('electron');

contextBridge.exposeInMainWorld(
  'studio',
  Object.freeze({
    call: (method, params = {}) => ipcRenderer.invoke('studio:call', method, params),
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
