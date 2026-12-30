// A deployed hero is no longer in the reserve. Its action, health and spell
// target come from the battle, independently of the remaining troop count.
export const REVIVE_SPELL = 26000098;

export function heroPower(equipment, catalogue) {
  let uses = 0, intervalMs = 0;
  for (const {id, level} of equipment) {
    const power = catalogue.get(id)?.power ?? {uses: 1};
    if (power.uses > uses) {
      uses = power.uses;
      intervalMs = power.intervalMs?.[level] ?? 0;
    }
  }
  return {uses, intervalMs};
}

export function plannedCasts(orders, source) {
  return orders.filter(order => order.kind === "hero_ability" && order.source_id === source);
}

export function plannedPower(power, orders, source, second) {
  const casts = plannedCasts(orders, source);
  const remaining = Math.max(0, power.uses - casts.length);
  // Orders can be entered out of chronological order.
  const cooling = casts.some(order => Math.abs(second - order.second) * 1000 < power.intervalMs);
  return {remaining, cooling};
}

export function portraitAction(hero, source, selected, spells) {
  if (selected === REVIVE_SPELL && spells > 0) {
    return hero?.state === "dead" && hero.revivable ?
      {kind: "spell", source_id: selected, target_hero: source} : null;
  }
  return hero?.state === "ready" ? {kind: "hero_ability", source_id: source} : null;
}

export function heroBadge(hero, tick, tickMs, target, t) {
  if (hero.reviving) return {badge: "♥", status: t("hero_reviving")};
  if (hero.state === "dead") return {badge: target ? "♥" : "×",
    status: t(target ? "hero_revive_target" : "hero_dead")};
  if (hero.state === "recalled") return {badge: "↩", status: t("hero_recalled")};
  const seconds = Math.max(0, Math.ceil((hero.readyTick - tick) * tickMs / 1000));
  const badge = hero.capacity > 1 && hero.uses > 0 ? String(hero.uses) : "";
  if (hero.state === "ready") return {badge,
    status: badge ? t("hero_uses_left", {count: hero.uses}) : t("live_use_ability")};
  if (hero.uses > 0 && seconds) return {badge, seconds,
    status: t("hero_cooling", {count: hero.uses, seconds})};
  return {badge: "", status: t("hero_alive")};
}

// One accepted activation fires every active item that still has a charge.
// The native snapshot counts the longest-lived item. A passive has no counter.
export function equipmentRemaining(uses, casts) {
  return uses > 0 ? Math.max(0, uses - casts) : null;
}

export function showEquipment(card, casts, t) {
  if (card.dataset.casts === String(casts)) return;
  card.dataset.casts = casts;
  const strip = card.querySelector(".unit-loadout");
  if (!strip) return;
  const descriptions = [];
  for (const badge of strip.children) {
    const {label, uses} = badge.dataset;
    const left = equipmentRemaining(Number(uses), casts);
    let status;
    if (left !== null) {
      badge.dataset.remaining = left;
      status = left ? t("equipment_remaining", {count: left}) : t("equipment_spent");
    } else if (uses === "0") status = t("local_passive");
    badge.title = [label, status].filter(Boolean).join(" · ");
    descriptions.push(badge.title);
  }
  card.setAttribute("aria-description", descriptions.join("\n"));
  card.dataset.hint = [card.dataset.description, ...descriptions].join("\n");
}

export function showHeroState(card, hero, tick, tickMs, target, t, planned = 0) {
  showEquipment(card, hero ? Math.max(0, hero.capacity - hero.uses) : planned, t);
  if (!hero && !card.hasAttribute("data-hero-state")) return;
  const count = card.querySelector(".unit-count");
  const info = [card.dataset.description, card.getAttribute("aria-description")].filter(Boolean).join("\n");
  if (!hero) {
    delete card.dataset.heroState;
    card.removeAttribute("data-revive-target");
    card.removeAttribute("data-reviving");
    card.removeAttribute("data-cooldown");
    card.removeAttribute("aria-label");
    card.dataset.hint = info;
    const health = card.querySelector(".unit-health");
    if (health) health.hidden = true;
    return;
  }
  const {badge, status, seconds} = heroBadge(hero, tick, tickMs, target, t);
  if (card.dataset.heroState !== hero.state) card.dataset.heroState = hero.state;
  card.toggleAttribute("data-revive-target", target);
  card.toggleAttribute("data-reviving", Boolean(hero.reviving));
  if (seconds) card.dataset.cooldown = seconds;
  else card.removeAttribute("data-cooldown");
  if (count.textContent !== badge) count.textContent = badge;
  const hint = [info, status].join("\n");
  if (card.dataset.hint !== hint) {
    card.dataset.hint = hint;
    card.setAttribute("aria-label", [card.dataset.description, status].join(" · "));
  }
  const health = card.querySelector(".unit-health");
  if (!health) return;
  health.hidden = hero.hp < 0 || !(hero.maxHp > 0) || hero.state === "recalled" || hero.state === "dead";
  if (!health.hidden) {
    health.value = hero.hp / hero.maxHp;
    const percent = 100 * health.value;
    health.style.setProperty("--life-color", percent > 50 ? "#92ec37" : percent > 25 ? "#ffca3b" : "#ff5844");
  }
}
