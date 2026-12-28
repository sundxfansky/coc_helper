// A card counts deployments, not units in storage. A siege and a direct
// Clan Castle drop share a single use, even when both are available.
export const CASTLE_DATA = 16000000;

export function deploymentRoster(army, displayLevels = {}) {
  if (army?.format_version !== 2) return (army?.units ?? []).map(unit => ({
    ...unit, level: displayLevels[unit.source_id] ?? unit.level, kind: "troop"
  }));
  const cards = [
    ...army.units.map(({id, level, count}) => ({kind:"troop", source_id:id, level, count})),
    ...army.heroes.map(hero => ({kind:"hero", source_id:hero.id, level:hero.level, count:1, hero})),
  ];
  for (const [group, kind] of [["spells", "spell"], ["sieges", "siege"]]) {
    const choices = new Map(army[group].map(({id, level, count}) =>
      [id, {source_id:id, kind, level, count, stock:count}]));
    for (const {id, level, count} of army.castle?.[group] ?? []) {
      const row = choices.get(id) ?? {source_id:id, kind, level, count:0, stock:0};
      row.donated = count;
      row.count += count;
      choices.set(id, row);
    }
    for (const row of choices.values()) {
      if (kind === "siege") row.count = 1;
      cards.push(row);
    }
  }
  if (army.castle?.units?.length) {
    const troops = army.castle.units;
    cards.push({kind: "castle", source_id: CASTLE_DATA, level: troops[0].level, count: 1, troops,
      passengers: troops.reduce((total, row) => total + row.count, 0)});
  }
  return cards;
}

export function plannedRemaining(unit, orders) {
  if (unit.kind === "siege" || unit.kind === "castle") {
    return orders.some(order => order.kind === "siege" || order.kind === "castle") ? 0 : 1;
  }
  return unit.count - orders.reduce((used, order) => used +
    ((!order.kind || order.kind === unit.kind) && order.source_id === unit.source_id ? order.count ?? 0 : 0), 0);
}
