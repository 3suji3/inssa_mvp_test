chrome.runtime.onInstalled.addListener(() => {
  chrome.storage.local.set({ serverUrl: "http://127.0.0.1:8010" });
});
