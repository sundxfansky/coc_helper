import {guest, guestKey} from "./guest.js";
import {api, locale, t} from "./i18n.js";

const LIMIT = 10;
const dates = new Intl.DateTimeFormat(locale, {dateStyle:"short", timeStyle:"short"});

// Store just the replay input and result. Native frame data stays transient.
// Insert and trim in the same transaction so two tabs cannot lose each other's saves.
function history(mode, change) {
  return new Promise((resolve, reject) => {
    const opening = indexedDB.open(guestKey("replays"), 1);
    opening.onupgradeneeded = () => opening.result.createObjectStore("battles", {keyPath:"id", autoIncrement:true});
    opening.onerror = () => reject(opening.error);
    opening.onsuccess = () => {
      const db = opening.result;
      const tx = db.transaction("battles", mode);
      const store = tx.objectStore("battles");
      tx.onabort = () => reject(tx.error);
      let result;
      tx.oncomplete = () => resolve(result);
      db.close();
      if (change) {
        change(store);
        const keys = store.getAllKeys();
        keys.onsuccess = () => {
          for (const key of keys.result.slice(0, -LIMIT)) store.delete(key);
        };
      } else {
        const rows = store.getAll();
        rows.onsuccess = () => { result = rows.result.reverse(); };
      }
    };
  });
}

function button(label, action) {
  const control = document.createElement("button");
  control.type = "button";
  control.className = "panel-toggle";
  control.textContent = t(label);
  control.addEventListener("click", action);
  return control;
}

function download(row) {
  const link = document.createElement("a");
  link.download = "replay-" + row.time + ".json";
  link.href = URL.createObjectURL(new Blob([JSON.stringify(row.recording)], {type:"application/json"}));
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}

export function recentReplays(play) {
  if (!guest) return null;
  const panel = document.getElementById("guest-replays");
  const list = document.getElementById("guest-replay-list");
  const status = document.getElementById("guest-replay-status");
  let generation = 0;
  let saveFailed = false;

  function unavailable() {
    status.textContent = t("guest_replay_unavailable");
  }

  function item(row) {
    const line = document.createElement("li");
    const label = document.createElement("span");
    const name = t(row.live ? "guest_replay_live" : "guest_replay_plan") + " · " + dates.format(row.time);
    const {stars, destruction} = row.recording.result;
    label.textContent = name + " · " + stars + " ★ · " + t("percent", {value:destruction});
    line.append(label, button("guest_replay_play", () => {
      if (panel.hidden) return;
      panel.open = false;
      play({name, document:row.recording});
    }), button("live_download", () => download(row)), button("ve_remove", async () => {
      if (!confirm(t("guest_replay_remove"))) return;
      try {
        await history("readwrite", store => store.delete(row.id));
        await refresh();
      } catch { unavailable(); }
    }));
    return line;
  }

  async function refresh() {
    const version = ++generation;
    list.replaceChildren();
    if (!panel.open) return;
    try {
      const rows = await history("readonly");
      if (version !== generation) return;
      status.textContent = t(rows.length ? "guest_replay_hint" : "guest_replay_empty");
      if (saveFailed) unavailable();
      list.replaceChildren(...rows.map(item));
    } catch { unavailable(); }
  }

  panel.addEventListener("toggle", refresh);
  return {
    enable(available) {
      panel.hidden = !available;
      if (!available) panel.open = false;
    },
    async save({recording, liveId}) {
      try {
        if (liveId) {
          const response = await api("/api/live/" + encodeURIComponent(liveId) + "/recording");
          if (!response.ok) throw Error();
          recording = await response.json();
        }
        if (!recording?.result) return;
        await history("readwrite", store => store.add({recording, live:Boolean(liveId), time:Date.now()}));
        saveFailed = false;
        await refresh();
      } catch {
        saveFailed = true;
        unavailable();
      }
    },
  };
}
