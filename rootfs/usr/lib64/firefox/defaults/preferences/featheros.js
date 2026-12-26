// fewer processes and smaller caches for low-memory PCs; all can be changed in about:config
pref("dom.ipc.processCount", 2);
pref("browser.tabs.unloadOnLowMemory", true);
pref("browser.cache.memory.capacity", 51200);
pref("browser.sessionhistory.max_total_viewers", 1);
// AV1 is the heaviest format to decode without a video chip; YouTube falls back to lighter ones
pref("media.av1.enabled", false);
