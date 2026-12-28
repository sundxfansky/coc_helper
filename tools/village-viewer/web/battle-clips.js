import { actionTimeline } from "./battle-actions.js";

// SC world art uses a 32 × 24 half-tile. The village canvas projects 24 × 18.
// Camera zoom is already in the canvas transform.
export const SC_TO_BOARD = 24 / 32;

function troopRatio(sheet, scale) {
  if (!(scale > 0 && sheet?.sourceSpan > 0 && sheet.ground && !sheet.modelSpan)) return;
  return SC_TO_BOARD * scale * sheet.sourceSpan / Math.max(sheet.w, sheet.h);
}

// Optional local SC sheets. No clock, timers or combat rules live here.
export function clipFrame(sheet, elapsedMs) {
  const phase = Math.max(0, elapsedMs) * sheet.fps / 1000 % sheet.original;
  return sheet.timeline ? sheet.timeline[Math.floor(phase)] : Math.floor(phase * sheet.frames / sheet.original);
}

export function craftedAppearance(item, value) {
  const choice = item.defense?.crafted?.[value?.id];
  if (!choice || !Array.isArray(value?.levels)) return;
  const upgrades = value.levels.reduce((sum, level) => sum + level - 1, 0);
  const stage = 1 + choice.thresholds.filter(limit => limit <= upgrades).length;
  return { id: value.id, stage, sprite: choice.sprites[stage - 1] };
}

export function buildingClipKey(item, value, replaced) {
  if (replaced || item.kind !== "building") return;
  const key = item.name + "/" + item.level;
  if (!item.defense || ["guardian", "hero_hall"].includes(item.defense.role)) return key;
  if (item.defense.role === "crafting_station") {
    const chosen = craftedAppearance(item, value);
    if (chosen?.sprite && chosen.sprite.url === item.sprite?.url) return `${chosen.id}/${chosen.stage}`;
    return;
  }
  if (item.defense.role === "inferno" && value?.ammo > 0 && ["single", "multi"].includes(value.mode)) {
    return key + "/" + value.mode;
  }
}

export function clipDirection(dx, dy) {
  const horizontal = Math.abs(dx - dy);
  const vertical = dx + dy;
  return Math.abs(vertical) < horizontal * .5 ? 1 : vertical < 0 ? 0 : 2;
}

// A projectile id is stable across replays. For melee attacks use the
// observed target and cycle. Never roll a new pose per animation frame.
function poseVariant(options, actor, event) {
  if (!options?.length) return;
  const total = options.reduce((n, option) => n + option.weight, 0);
  const seed = actor.id ^ Math.imul(actor.target ?? 0, 2654435761) ^ event;
  let choice = ((Math.imul(seed ^ (seed >>> 16), 0x85ebca6b) >>> 0) / 2**32) * total;
  for (const option of options) {
    choice -= option.weight;
    if (choice < 0) return option;
  }
}

export function actorClip(poses, actor, tick, tickMs, cue = {}, settings = {}, sheets = {}, victoryMs) {
  const phase = (actor.id % 37) * 47;
  const moving = actor.moving && (tick - actor.tick) * tickMs < 180;
  const elapsed = Math.max(0, tick - actor.actionTick) * tickMs;
  // A stationary unit facing its target can be aiming, healing or repairing.
  // This is a visual approximation only. It never signals a hit to the viewer.
  const attack = !moving && actor.target > 0 && actor.aiming && poses.attack && elapsed >= 48;
  const age = event => (tick - (event ?? -Infinity)) * tickMs;
  const duration = (name, keys = poses[name]) => {
    const sheet = sheets[keys?.[0]];
    return sheet ? 1000 * sheet.original / sheet.fps : 0;
  };
  function gesture(name, time, keys = poses[name]) {
    if (!(time >= 0 && time < duration(name, keys))) return;
    return { key: keys[keys.length === 3 ? actor.direction : 0],
      flip: keys.length === 3 && actor.facing < 0, elapsed: time, action: name };
  }
  if (actor.dead) return gesture("die", age(cue.dead));
  const power = gesture("ability", age(cue.ability));
  if (power) return power;
  if (victoryMs !== undefined && actor.team === 0 && poses.celebrate) {
    const keys = poseVariant(settings.celebrate?.variants, actor, 0)?.keys;
    const length = duration("celebrate", keys);
    const ms = settings.celebrate?.loop ? victoryMs % length : Math.min(victoryMs, length - 1);
    return gesture("celebrate", ms, keys);
  }
  const transition = (actor.flying && gesture("jump", age(cue.lift))) ||
    (!settings.spawn?.shared?.length && !attack && gesture("spawn", age(cue.born))) ||
    (moving && gesture("hide", age(cue.start))) ||
    (!moving && (gesture("appear", age(cue.stop)) || gesture("activate", age(cue.stop)))) ||
    gesture("attack2", age(cue.summon));
  if (transition) return transition;
  if (actor.buildingTarget && !moving && poses.work1 && poses.work2) {
    const task = (actor.target ^ actor.id) & 1 ? "work1" : "work2";
    return gesture(task, elapsed % duration(task));
  }
  const variants = settings.attack?.variants;
  if (cue.shot !== undefined && !moving) {
    const variant = poseVariant(variants, actor, cue.projectile);
    const keys = variant?.keys ?? poses.attack;
    const sheet = sheets[keys?.[0]];
    const marker = variant ? variant.actionFrame : settings.attack?.actionFrame;
    // A few source markers are in a parent timeline, outside the SC clip.
    const contact = marker >= 0 && marker < sheet?.original ? marker : 0;
    const observed = sheet && gesture("attack", age(cue.shot) + contact * 1000 / sheet.fps, keys);
    if (observed) return observed;
  }
  if (!moving && !attack && elapsed > 160) {
    const resting = poses.parked ? "parked" : poses.busy ? "busy" : null;
    if (resting) {
      const keys = poseVariant(settings[resting]?.variants, actor, 0)?.keys;
      return gesture(resting, elapsed % duration(resting, keys), keys);
    }
  }
  const period = attack && actor.info?.attackMs > 0 ? actor.info.attackMs : 0;
  const cycle = attack && variants ? Math.floor((elapsed - 48) / (period || duration("attack") || 1)) : 0;
  const keys = moving ? poses.walk : attack ?
    poseVariant(variants, actor, cycle)?.keys ?? poses.attack : poses.idle;
  // Some SC exports have only a walk cycle. Hold its neutral frame rather
  // than changing to a portrait or playing an attack while stationary.
  const chosen = keys ?? poses.idle ?? poses.walk;
  if (!chosen) return;
  const directional = chosen.length === 3;
  const index = directional ? actor.direction : 0;
  const still = !moving && !attack && !poses.idle;
  const action = chosen === poses.walk ? "walk" : chosen === poses.idle ? "idle" : "attack";
  return { key: chosen[index], flip: directional && actor.facing < 0, still, action,
    drift: moving && !poses.walk, elapsed: still ? 0 : attack ? elapsed - 48 : tick * tickMs + phase,
    period };
}

export function sceneryClip(placement, cue, now, step, index) {
  const { name, level, mode, base, empty } = placement;
  if (empty) return;
  const prefix = name + "/" + level + "/";
  const variant = name === "Air Sweeper" || name === "Firespitter" ? base :
    name === "Revenge Tower" ? cue.tier : mode;
  const keyOf = (action, suffix) => index.buildings[prefix + action +
    (suffix === undefined ? "" : "/" + suffix)];
  const elapsed = event => (now - (event ?? -Infinity)) * step;
  if (name === "Town Hall") {
    const key = keyOf("weapon") ?? keyOf("opening");
    const sheet = index.sheets[key];
    if (!sheet || !(cue.activation <= now)) return;
    const { activeFrame, original, fps, fires } = sheet;
    const age = Math.floor(elapsed(cue.activation) * fps / 1000);
    // The opening-only exports end on the open roof. The armed exports
    // start with a closed reference frame, then an opening and a hold/loop.
    if (!activeFrame) return { key, selector: Math.min(age, original - 1), ms: 0 };
    if (age + 1 < activeFrame) return { key, selector: age + 1, ms: 0 };
    const shot = Math.floor(elapsed(cue.shot) * fps / 1000);
    const firing = fires && shot >= 0 && shot < original - activeFrame - 1;
    const offset = fires ? (firing ? shot + 1 : 0) :
      Number.isFinite(age) ? (age + 1 - activeFrame) % (original - activeFrame) : 0;
    return { key, selector: activeFrame + offset, ms: 0, fired: firing };
  }
  function sequence(start, stages) {
    let ms = elapsed(start);
    if (!Number.isFinite(ms) || ms < 0) return;
    for (const [action, suffix] of stages) {
      const key = keyOf(action, suffix);
      const sheet = index.sheets[key];
      if (!sheet) continue;
      const duration = sheet.original * 1000 / sheet.fps;
      if (ms < duration) return { key, ms };
      ms -= duration;
    }
  }
  const first = sequence(cue.trigger, [["trigger", variant]]) ||
    sequence(cue.transition, [["transition", cue.tier]]);
  if (first) return first;
  const angle = cue.angle ?? cue.aim;
  const aim = keyOf("aim", variant);
  if (name !== "Air Sweeper" || cue.angle === undefined || cue.angle === base) {
    const direction = ["Monolith", "Scattershot"].includes(name) ? Math.round(angle / 45) * 45 % 360 : variant;
    const shot = sequence(cue.shot, [["attack", direction], ["load", direction]]);
    if (shot) return { ...shot, fired: true };
  }
  if (name === "Eagle Artillery" && (cue.activation <= now || cue.shot <= now)) {
    const key = keyOf("activating");
    const sheet = index.sheets[key];
    if (sheet) {
      const waking = cue.shot === undefined && sequence(cue.activation, [["activating"]]);
      return waking || { key, selector: sheet.original - 1, ms: 0 };
    }
  }
  if (aim && (angle >= 0 || name === "Revenge Tower")) {
    const frames = index.sheets[aim].original;
    return { key: aim, selector: angle >= 0 ? Math.round(angle * frames / 360) % frames : 0, ms: 0 };
  }
}

function validSheet(s) {
  if (!s || ![s.w, s.h, s.columns, s.frames, s.original, s.fps].every(x => Number.isInteger(x) && x > 0)) return false;
  const b = s.bounds;
  if (s.timeline && (!Array.isArray(s.timeline) || s.timeline.length !== s.original ||
      !s.timeline.every(i => Number.isInteger(i) && i >= 0 && i < s.frames))) return false;
  if (s.rest && (!Array.isArray(s.rest) || s.rest.length !== 4 || !s.rest.every(Number.isFinite) ||
      s.rest[2] <= 0 || s.rest[3] <= 0)) return false;
  if (s.ground && (!Array.isArray(s.ground) || s.ground.length !== 2 || !s.ground.every(Number.isFinite) ||
      s.ground[0] < 0 || s.ground[0] > s.w || s.ground[1] < 0 || s.ground[1] > s.h)) return false;
  return s.frames <= 512 && s.w <= 256 && s.h <= 256 && Array.isArray(b) && b.length === 4 &&
    b.every(Number.isFinite) && b[0] >= 0 && b[1] >= 0 && b[2] > 0 && b[3] > 0 &&
    b[0] + b[2] <= s.w && b[1] + b[3] <= s.h;
}

export function battleClips(redraw, loadIndex = () => fetch("/api/battle-clips").then(r => r.json()),
                            makeImage = () => new Image(), refreshGround = redraw) {
  // Ruins, tower crews and short one-shot transitions must survive bursts
  // of unit poses, including while their images are still decoding.
  const cache = new Map(), resident = new Map(), frozenAt = new Map();
  const cues = actionTimeline();
  let village = false;
  let preloadRuins = false, preparedVillage, preparedActions;
  let observed = false, previousTracks, finished = false;
  let index, pendingIndex, loading, enabled = false, visible = true, paused = false, tickMs = 0;

  function clearObservations() {
    frozenAt.clear();
    cues.reset();
    observed = false;
    previousTracks = undefined;
  }

  function sheetEntry(key, pin) {
    if ((!enabled && !village) || !visible) return;
    const sheet = index?.sheets?.[key];
    if (!sheet) return;
    const pinned = resident.get(key);
    if (pinned) return pinned;
    let entry = cache.get(key);
    if (entry && !pin && cache.size < 96) return entry;
    if (!entry) {
      if (paused) return;
      if (!/^[0-9a-f]{20}$/.test(key) || !validSheet(sheet)) return;
      const image = makeImage();
      entry = { frames: [], ready: false, sheet };
      image.onload = () => {
        if (cache.get(key) !== entry && resident.get(key) !== entry) return;
        if (image.naturalWidth !== sheet.w * sheet.columns ||
            image.naturalHeight !== sheet.h * Math.ceil(sheet.frames / sheet.columns)) return;
        const [x, y, width, height] = sheet.bounds;
        for (let i = 0; i < sheet.frames; i++) {
          entry.frames.push({ image, left: i % sheet.columns * sheet.w + x,
            top: Math.floor(i / sheet.columns) * sheet.h + y, width, height, rest: sheet.rest });
        }
        entry.ready = !paused;
        if ((enabled || village) && visible && !paused) {
          if (entry.onGround) refreshGround();
          else if (entry.inMotion) redraw();
        }
      };
      entry.loaded = new Promise(resolve => {
        const decode = image.onload;
        image.onload = () => { decode(); resolve(); };
        image.onerror = resolve;
      });
      image.decoding = "async";
      image.src = "/battle-clips/" + key + ".png?v=" + [sheet.w, sheet.h, sheet.frames].join("-");
    }
    if (pin) {
      cache.delete(key);
      resident.set(key, entry);
    } else {
      cache.delete(key);
      cache.set(key, entry);
      if (cache.size > 96) cache.delete(cache.keys().next().value);
    }
    return entry;
  }

  function frame(key, ms, period = 0, selector) {
    const entry = sheetEntry(key, false);
    if (!entry) return;
    entry.inMotion = true;
    if (!entry.ready) return;
    const { sheet } = entry;
    const time = period ? Math.min(ms % period, (sheet.original - 1) * 1000 / sheet.fps) : ms;
    return entry.frames[selector === undefined ? clipFrame(sheet, time) :
      (sheet.timeline?.[selector] ?? selector)];
  }

  function ruinKey(item) {
    return index?.buildings[item.name + "/" + item.level + "/rubble"];
  }

  function prepareActions(placements) {
    const keys = new Set();
    for (const { name, level, kind } of placements.values()) {
      if (kind !== "building") continue;
      const base = name + "/" + level;
      if (name === "Town Hall") {
        keys.add(index.buildings[base + "/weapon"] ?? index.buildings[base + "/opening"]);
      } else if (name === "Revenge Tower") {
        for (const tier of [2, 3, 4]) {
          keys.add(index.buildings[base + "/transition/" + tier]);
          keys.add(index.buildings[base + "/aim/" + tier]);
        }
      }
      const crew = index.settings?.[base]?.crew;
      if (!crew) continue;
      const poses = index.actors[crew.actor];
      for (const pose of [poses?.idle, poses?.attack]) for (const key of pose ?? []) keys.add(key);
    }
    for (const key of keys) if (key) sheetEntry(key, true);
  }

  function clock(id, tick, frozen) {
    if (!frozen) {
      frozenAt.delete(id);
      return tick;
    }
    if (!frozenAt.has(id)) frozenAt.set(id, tick);
    return frozenAt.get(id);
  }

  return {
    // The map switch changes only the presentation. Keep the current clock,
    // pause, final state and loaded sheets across switches and replay resets.
    setVisible(show) {
      if (visible === show) return;
      visible = show;
      if (!show) clearObservations();
      // Debris is baked into the cached ground even when actors are moving.
      if (enabled || village) refreshGround();
    },
    configure(on, step, hold = false, destruction = true) {
      village = false;
      finished = false;
      preloadRuins = destruction;
      if (visible && (enabled !== on || (on && hold !== paused))) redraw();
      if (!on && enabled) clearObservations();
      // Do not let a late image decode change a paused scene, including
      // when the user switches from top-down while the clock is stopped.
      if (paused && !hold) {
        let changed = Boolean(pendingIndex);
        if (pendingIndex) index = pendingIndex;
        pendingIndex = undefined;
        for (const entry of cache.values()) if (entry.frames.length) entry.ready = true;
        for (const entry of resident.values()) {
          if (!entry.ready && entry.frames.length) {
            entry.ready = true;
            if (entry.onGround) changed = true;
          }
        }
        if (changed && on && visible) refreshGround();
      }
      paused = hold;
      enabled = on;
      tickMs = step;
    },
    // A seek discards events, but the same recording still uses the same sheets.
    async prime(actors) {
      if (!enabled || !visible || paused) return;
      this.ready(true);
      await loading;
      if (!index || paused || !enabled) return;
      const warm = new Set();
      for (const actor of actors) {
        const poses = index.actors[actor];
        for (const name of ["idle", "walk", "attack"]) {
          for (const key of poses?.[name] ?? []) {
            if (warm.size < 24) warm.add(key);
          }
        }
      }
      await Promise.all([...warm].map(key => sheetEntry(key, false)?.loaded));
    },
    reset(keepSheets = false) {
      finished = false;
      enabled = village = false;
      tickMs = 0;
      paused = false;
      if (pendingIndex) index = pendingIndex;
      pendingIndex = undefined;
      if (!keepSheets) {
        cache.clear();
        resident.clear();
      }
      preparedVillage = preparedActions = undefined;
      clearObservations();
    },
    // Preview shares the atlas cache, but never observes combat, preloads
    // destruction art or advances a replay clock.
    villageReady(active) {
      village = active && !enabled && !tickMs && !paused;
      return village && this.ready(true, true);
    },
    villageFrame(key, id, ms) {
      const sheet = village && visible && index?.buildings[key];
      if (sheet) return frame(sheet, ms + (id % 29) * 71);
    },
    ready(isometric, preview = false) {
      if (!(enabled || (preview && village)) || !visible || !isometric) return false;
      if (!loading && !paused) {
        loading = loadIndex().then(data => {
          if (data?.version === 1 && data.actors && data.buildings && data.sheets) {
            if (paused) pendingIndex = data;
            else {
              index = data;
              if ((enabled || village) && visible) refreshGround();
            }
          }
        }).catch(() => { /* Keep the original art if local clips cannot be read. */ });
      }
      return Boolean(index);
    },
    finish() {
      if (!enabled) return;
      // Keep native rubble and surviving units on the final board. No
      // pending shot, trap or death should hang in mid-animation.
      finished = true;
      cues.deaths.clear();
      if (visible) redraw();
    },
    observe(tick, placements, tracks, layers) {
      if (!enabled || !visible || finished) return;
      if (!paused && index && placements !== preparedActions) {
        preparedActions = placements;
        prepareActions(placements);
      }
      if (preloadRuins && !paused && index && placements !== preparedVillage) {
        preparedVillage = placements;
        for (const item of placements.values()) {
          const key = ruinKey(item);
          if (key && !resident.has(key)) sheetEntry(key, true);
        }
      }
      if (cues.begin(tick, tickMs, index, placements)) previousTracks = undefined;
      cues.townHall(layers.health, layers.destroyed, tracks);
      cues.defenses(layers.defenses, layers.idFor, !observed);
      cues.beams(layers.beams, layers.idFor);
      cues.spells(layers.spells, layers.destroyed, layers.setting);
      if (tracks && tracks !== previousTracks) {
        cues.units(tracks, layers.recallPossible, layers.events?.exits);
        previousTracks = tracks;
      }
      cues.orders(layers.events);
      cues.projectiles(layers.projectiles, layers.destroyed, layers.arcs);
      observed = true;
    },
    deaths: cues.deaths,
    get step() { return tickMs; },
    power(id, tick) {
      if (finished || !visible || !enabled) return;
      const cue = cues.actors.get(id);
      const elapsed = (tick - cue?.ability) * tickMs;
      if (elapsed >= 0 && elapsed < 1100) return { progress: elapsed / 1100, icons: cue.icons };
    },
    recoil(id, tick) {
      if (finished || !visible || !enabled) return;
      const cue = cues.buildings.get(id);
      const elapsed = (tick - cue?.shot) * tickMs;
      if (elapsed >= 0 && elapsed < 210 && cue.aim >= 0 && cue.played !== cue.shot)
        return { angle: cue.aim, progress: elapsed / 210 };
    },
    rubble(item) {
      const entry = sheetEntry(ruinKey(item), true);
      if (!entry) return;
      entry.onGround = true;
      if (!entry.ready) return;
      const { sheet } = entry;
      const selector = item.id % sheet.original;
      return entry.frames[sheet.timeline?.[selector] ?? selector];
    },
    building(key, id, tick, frozen, placement) {
      const now = clock(id, tick, frozen);
      const cue = cues.buildings.get(id);
      if (cue && placement) {
        const held = finished ? { aim:cue.aim, angle:cue.angle, tier:cue.tier,
          activation: cue.activation !== undefined || cue.shot !== undefined ? -Infinity : undefined } : cue;
        const action = sceneryClip(placement, held, now, tickMs, index);
        if (action) {
          const pose = frame(action.key, action.ms, 0, action.selector);
          if (pose && action.fired) cue.played = cue.shot;
          if (pose) return pose;
        }
      }
      // Sleeping builders are village-only, never displayed on an armed hut.
      if (placement?.name === "Builders Hut" || placement?.name === "BOBs Hut") return;
      const sheet = index?.buildings[key];
      if (sheet) return frame(sheet, now * tickMs + (id % 29) * 71);
    },
    // Tower actors are decoration attached to a placement, not independent
    // combat units. Use only observed launch directions, never pick a target.
    crew(key, id, time, frozen) {
      if (!visible || !(village || enabled)) return;
      const crew = index?.settings?.[key]?.crew;
      const poses = index?.actors[crew?.actor];
      if (!crew?.positions || !poses?.idle) return;
      const now = village ? time : clock(id, time, frozen);
      const cue = !village && !finished && cues.buildings.get(id);
      const elapsed = (now - (cue?.shot ?? -Infinity)) * tickMs;
      const result = [];
      for (const [i, [x, y]] of crew.positions.entries()) {
        const angle = cue?.volley?.angles[i] ?? cue?.aim ?? cue?.angle;
        const radians = (angle ?? 45) * Math.PI / 180;
        const dx = Math.cos(radians), dy = Math.sin(radians);
        const direction = clipDirection(dx, dy);
        const shot = poses.attack?.[direction];
        const attack = index.sheets[shot];
        const firing = attack && Number.isFinite(elapsed) && elapsed >= 0 && (!cue.volley || i < cue.volley.angles.length);
        // A projectile is first seen at release, not when the wind-up began.
        const ms = firing ? elapsed + crew.actionFrame * 1000 / attack.fps : Infinity;
        const fire = firing && ms < attack.original * 1000 / attack.fps;
        const source = fire ? shot : poses.idle[direction];
        const sheet = index.sheets[source];
        const phase = (village ? time : now * tickMs) + (id % 29) * 71 + i * 173;
        const image = frame(source, fire ? ms : phase);
        // Fall back to the complete still until *all* the actors are decoded.
        if (!image || !sheet?.ground) return;
        const flip = dx < dy;
        const [gx, gy] = sheet.ground;
        result.push({ image, flip, x: x - (flip ? image.width - gx : gx) * crew.scale,
          y: y - gy * crew.scale, scale: crew.scale, moving: sheet.frames > 1 });
      }
      return result;
    },
    actor(actor, tick, frozen, victoryMs) {
      // The supplied alternate pet skin is the non-attacking variant.
      // A bearing alone is insufficient to identify an attack on this tick.
      const alternate = !actor.dead && !finished && !(actor.target > 0) && index?.actors[actor.type + "/alt"];
      const variant = actor.type + (alternate ? "/alt" : actor.flying ? "/air" : "");
      const exact = actor.type + "/" + actor.level;
      const lookup = index?.actors[variant] ? variant : index?.actors[actor.type] ? actor.type : exact;
      const poses = index?.actors[lookup];
      if (!poses) return;
      const cue = finished ? undefined : actor.dead ? { dead: actor.tick } : cues.actors.get(actor.id);
      const unit = finished ? { ...actor, moving:false, aiming:false } : actor;
      const choice = actorClip(poses, unit, clock(actor.id, tick, frozen), tickMs, cue,
        index.settings?.[lookup], index.sheets, victoryMs);
      if (!choice) return;
      const image = frame(choice.key, choice.elapsed, choice.period);
      if (!image) return;
      const sheet = index.sheets[choice.key];
      const [x, y, w, h] = sheet.rest ?? sheet.bounds;
      const [originX, originY] = sheet.ground ?? [x + w / 2, y + h];
      const model = sheet.modelSpan > 0;
      // Preserve each pixel's board scale rather than fitting a wing, sword
      // or explosion into the same box as the hero's body.
      const scales = index.settings?.[lookup]?.scales;
      const ratio = troopRatio(sheet, scales?.[choice.action]) ??
        actor.size / Math.max(w, h, model ? 0 : Math.max(image.width, image.height) / 1.65);
      const neutral = poses.idle ?? poses.walk;
      const idle = index.sheets[neutral?.[neutral.length === 3 ? actor.direction : 0]];
      const rest = idle?.rest;
      // Health and beam anchors use the neutral silhouette. In particular
      // the Logger carries a log overhead and the Phoenix floats above zero.
      const vertical = rest && idle.modelSpan ? rest[1] + rest[3] - idle.bounds[1] : rest?.[3];
      const idleRatio = troopRatio(idle, poses.idle ? scales?.idle : scales?.walk);
      const bodyHeight = idleRatio ? idle.ground[1] * idleRatio :
        actor.size * (rest ? vertical / Math.max(rest[2], rest[3]) : 1);
      const single = sheet.frames === 1 && !frozen && !finished && !actor.dead;
      const hover = (choice.drift || single) && actor.flying && !frozen && !sheet.ground ?
        Math.sin(choice.elapsed / 240) * actor.size * .04 : 0;
      const breath = single && actor.flying && sheet.ground ? 1 + .026 * Math.sin(choice.elapsed / 300) :
        single && !actor.flying && actor.info?.kind !== "siege" ? 1 + .014 * Math.sin(choice.elapsed / 280) : 1;
      const fade = actor.dead ? Math.max(0, 1 - choice.elapsed / Math.min(850, 1000 * sheet.original / sheet.fps)) : 1;
      return { image, flip: choice.flip, width: image.width * ratio, height: image.height * ratio * breath, fade, bodyHeight, hover,
        bakedShadow: Boolean(sheet.ground), offset: (sheet.bounds[0] - originX) * ratio,
        bottom: (sheet.bounds[1] + image.height - originY) * ratio * breath };
    },
  };
}
