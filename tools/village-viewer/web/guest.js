// Only the public identifier is visible to JavaScript. The browser sends the
// signed HttpOnly cookie itself. A personal offline viewer keeps its old keys.
export const guest = globalThis.document?.documentElement?.dataset?.guest;
export const guestKey = key => guest ? "guest:" + guest + ":" + key : key;

export function migrateProjects(storage, id) {
  const marker = "cochelper:legacy-editor-owner";
  if (storage.getItem(marker) === null) storage.setItem(marker, id);
  if (storage.getItem(marker) !== id) return;
  const projects = [];
  for (let index = 0; index < storage.length; index++) {
    const key = storage.key(index);
    if (/^playground:editor:(save|draft):/.test(key)) projects.push(key);
  }
  for (const key of projects) {
    const target = "guest:" + id + ":" + key;
    const value = storage.getItem(key);
    if (value !== null && storage.getItem(target) === null) {
      storage.setItem(target, value);
      storage.removeItem(key);
    }
  }
}

if (guest) {
  // Claim only pre-upgrade projects already in this browser. A different
  // guest created after a cookie reset must never inherit the old projects.
  try { migrateProjects(localStorage, guest); } catch { /* Storage may be full or disabled. */ }
}
