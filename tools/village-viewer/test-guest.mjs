import assert from "node:assert/strict";
import test from "node:test";
import {guestKey, migrateProjects} from "./web/guest.js";

class Storage extends Map {
  get length() { return this.size; }
  key(i) { return Array.from(this.keys())[i]; }
  getItem(key) { return this.get(key) ?? null; }
  setItem(key, value) { this.set(key, value); }
  removeItem(key) { this.delete(key); }
}

const project = "playground:editor:save:farm";
const draft = "playground:editor:draft:home";
const appearance = "playground.appearance.v1";

test("legacy projects migrate only to the original guest without moving display settings", () => {
  const store = new Storage([[project, "project"], [draft, "draft"], [appearance, "light"]]);
  migrateProjects(store, "one");
  assert.equal(store.get("guest:one:" + project), "project");
  assert.equal(store.get("guest:one:" + draft), "draft");
  assert.equal(store.has(project), false);
  assert.equal(store.get(appearance), "light");
  store.set(project, "another legacy save");
  migrateProjects(store, "two");
  assert.equal(store.has("guest:two:" + project), false);
  migrateProjects(store, "one");
  assert.equal(store.get("guest:one:" + project), "project");
  assert.equal(store.get(project), "another legacy save");
});

test("a failed write retains the original project and permits a retry for the same owner", () => {
  const store = new Storage([[project, "layout"]]);
  store.setItem = (key, value) => {
    if (key.endsWith(project)) throw Error("storage full");
    store.set(key, value);
  };
  assert.throws(() => migrateProjects(store, "one"), /storage full/);
  assert.equal(store.get(project), "layout");
  delete store.setItem;
  migrateProjects(store, "two");
  assert.equal(store.has("guest:two:" + project), false);
  migrateProjects(store, "one");
  assert.equal(store.get("guest:one:" + project), "layout");
});

test("offline keys stay unchanged and browser guests have separate namespaces", async t => {
  assert.equal(guestKey(project), project);
  const storage = new Storage();
  globalThis.localStorage = storage;
  globalThis.document = {documentElement:{dataset:{guest:"a"}}};
  t.after(() => { delete globalThis.document; delete globalThis.localStorage; });
  const a = await import("./web/guest.js?first");
  document.documentElement.dataset.guest = "b";
  const b = await import("./web/guest.js?second");
  for (const key of [project, draft, "playground:editor:transfer", "playground.lastHome", "replays"]) {
    assert.notEqual(a.guestKey(key), b.guestKey(key));
    assert.notEqual(a.guestKey(key), key);
  }
});
