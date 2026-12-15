//! Offline, explicit CoC-AI model. No vendor library, account or replay decoding.
use coc_engine::*;
use serde::Deserialize;
use serde_json::{json, Value};
use std::collections::{HashMap, HashSet};
use std::sync::OnceLock;

#[cfg(not(feature = "intl-model"))]
const FORMAT: &str = "cn-model-191000001/v1";
#[cfg(feature = "intl-model")]
const FORMAT: &str = "intl-model-190032019/v1";
const STEP_MS: u32 = 100;
const REQUEST_MS: u32 = 16;
const LIMIT: u32 = 400; // local complexity limit, not a claim about camp capacity

#[derive(Deserialize, PartialEq)]
#[serde(deny_unknown_fields)]
struct Identity {
    package: String,
    abi: String,
    build: u32,
    content: String,
}
#[derive(Deserialize)]
struct Catalog {
    identity: Identity,
    objects: HashMap<u32, Structure>,
    troops: HashMap<u32, Unit>,
}
#[derive(Deserialize)]
struct Structure {
    building: Option<BuildingId>,
    wall: Option<String>,
    trap: Option<TrapId>,
    hp: Vec<Option<u32>>,
    minimum: Vec<Option<u8>>,
}
#[derive(Deserialize)]
struct Unit {
    troop: TroopId,
    space: u32,
    attack_ms: u32,
    levels: Vec<[u32; 2]>,
}
fn catalog() -> Result<&'static Catalog, String> {
    static DATA: OnceLock<Result<Catalog, String>> = OnceLock::new();
    DATA.get_or_init(|| {
        #[cfg(not(feature = "intl-model"))]
        let raw = include_str!("../builds/cn/native/model-191000001/tables.json");
        #[cfg(feature = "intl-model")]
        let raw = include_str!("../builds/intl/model-190032019/tables.json");
        serde_json::from_str(raw).map_err(|e| e.to_string())
    })
    .as_ref()
    .map_err(Clone::clone)
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Request {
    format: String,
    identity: Identity,
    level: Level,
    attacker: Attacker,
    defender: Defender,
    cmd: Vec<Order>,
    #[serde(default, rename = "sampleSteps")]
    sample_steps: Vec<u32>,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Level {
    buildings: Vec<Object>,
    traps: Vec<Object>,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Object {
    id: u32,
    data: u32,
    lvl: usize,
    x: u8,
    y: u8,
    #[serde(default)]
    direction: u16,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Defender {
    town_hall_lvl: u8,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Attacker {
    units: Vec<Entry>,
    unit_upgrades: Vec<Entry>,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Entry {
    id: u32,
    cnt: u16,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Order {
    ct: u32,
    c: DropOrder,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct DropOrder {
    base: Clock,
    d: u32,
    x: u16,
    y: u16,
    a: bool,
    s: u8,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Clock {
    t: u32,
}

struct World {
    env: BattleEngine,
    ids: Vec<u32>,
    walls: Vec<u32>,
    levels: HashMap<u32, usize>,
}
fn prepare(req: &Request, cat: &Catalog) -> Result<World, String> {
    if req.format != FORMAT || req.identity != cat.identity || req.defender.town_hall_lvl != 17 {
        return Err(format!("expected {FORMAT}, TH18 (index 17)"));
    }
    if req.level.buildings.len() > 1936
        || req.level.traps.len() > 255
        || req.cmd.len() > LIMIT as usize
    {
        return Err("too many objects or commands".into());
    }
    if req.sample_steps.len() > 128
        || req.sample_steps.windows(2).any(|w| w[0] >= w[1])
        || req.sample_steps.last().is_some_and(|s| *s > MAX_TICKS)
    {
        return Err("expected up to 128 increasing sample steps in 0..1800".into());
    }
    let mut layout = VillageLayout {
        name: FORMAT.into(),
        buildings: vec![],
        walls: vec![],
        traps: vec![],
        defending_heroes: vec![],
        defending_cc_troops: vec![],
    };
    let mut unique = HashSet::new();
    let (mut ids, mut walls, mut hp, mut wall_hp) = (vec![], vec![], vec![], vec![]);
    let mut halls = 0;
    for (is_trap, list) in [(false, &req.level.buildings), (true, &req.level.traps)] {
        for o in list {
            let spec = cat
                .objects
                .get(&o.data)
                .ok_or_else(|| format!("unsupported data {}", o.data))?;
            if !unique.insert(o.id)
                || o.x >= 47
                || o.y >= 47
                || o.direction >= 360
                || is_trap != spec.trap.is_some()
                || !matches!(spec.minimum.get(o.lvl), Some(Some(0..=18)))
            {
                return Err(format!(
                    "invalid object {}: check id, kind, coordinate or level",
                    o.id
                ));
            }
            if let Some(trap_id) = spec.trap {
                if o.direction != 0 {
                    return Err("trap direction not supported".into());
                }
                layout.traps.push(PlacedTrap {
                    instance_id: layout.traps.len() as u16 + 1,
                    trap_id,
                    tile_x: o.x,
                    tile_y: o.y,
                    mode: TrapMode::Default,
                });
                continue;
            }
            let health = spec.hp[o.lvl].ok_or("missing object HP")? as f32;
            if spec.wall.is_some() {
                if o.direction != 0 {
                    return Err("wall direction not supported".into());
                }
                layout.walls.push((o.x, o.y));
                walls.push(o.id);
                wall_hp.push(health);
                continue;
            }
            let building_id = spec.building.ok_or("unknown building")?;
            // Model defaults follow the TH18 control, not the game's hidden state.
            let mode = match building_id {
                BuildingId::TownHall => {
                    halls += 1;
                    if o.lvl != 17 {
                        return Err("expected TH18".into());
                    }
                    DefenseMode::GuardianSmasher
                }
                BuildingId::InfernoTower => DefenseMode::InfernoMulti,
                BuildingId::XBow => DefenseMode::XBowAirAndGround,
                BuildingId::SpellTower => DefenseMode::SpellTowerRage,
                BuildingId::MultiGearTower => DefenseMode::MultiGearLongRange,
                _ => DefenseMode::Default,
            };
            ids.push(o.id);
            hp.push(health);
            layout.buildings.push(PlacedBuilding {
                instance_id: ids.len() as u16,
                building_id,
                tile_x: o.x,
                tile_y: o.y,
                mode,
                direction_deg: o.direction as f32,
            });
        }
    }
    if halls != 1 {
        return Err("need exactly one town hall".into());
    }
    let valid = validate_layout(&layout);
    if !valid.is_valid {
        return Err(valid.errors[0].clone());
    }
    let a = &req.attacker;
    let levels: HashMap<_, _> = a
        .unit_upgrades
        .iter()
        .map(|e| (e.id, e.cnt as usize))
        .collect();
    if levels.is_empty() || levels.len() != a.unit_upgrades.len() || levels.len() != a.units.len() {
        return Err("expected one level per troop type".into());
    }
    let mut army = ArmyLoadout {
        name: FORMAT.into(),
        troops: vec![],
        spells: vec![],
        heroes: vec![],
        hero_equipment: vec![],
        siege_machine: None,
        cc_troops: vec![],
        cc_spells: vec![],
    };
    let mut budget = LIMIT;
    let mut counts = HashMap::new();
    for entry in &a.units {
        let unit = cat.troops.get(&entry.id).ok_or("unsupported troop")?;
        let level = *levels.get(&entry.id).ok_or("missing troop level")?;
        if level >= unit.levels.len()
            || entry.cnt == 0
            || counts.insert(entry.id, entry.cnt).is_some()
        {
            return Err("invalid level, duplicate or empty troop".into());
        }
        budget = budget
            .checked_sub(unit.space * u32::from(entry.cnt))
            .ok_or("model housing limit exceeded")?;
        army.troops.push((unit.troop, entry.cnt));
    }
    let mut last = None;
    for order in &req.cmd {
        let c = &order.c;
        if order.ct != 7962
            || c.a
            || c.s != 0
            || c.x >= 50 * 512
            || c.y >= 50 * 512
            || c.base.t >= 11250
            || c.step() >= MAX_TICKS
            || last.is_some_and(|t| t >= c.base.t)
        {
            return Err("invalid deployment, coordinate or order time".into());
        }
        last = Some(c.base.t);
        let n = counts.get_mut(&c.d).ok_or("troop not in army")?;
        *n = n.checked_sub(1).ok_or("too many deployments")?;
    }
    let mut env = BattleEngine::new(&layout, &army);
    env.total_hp_pool = 0.;
    for (b, h) in env.buildings.iter_mut().zip(hp) {
        b.hp = h;
        b.max_hp = h;
        if b.counts_for_destruction {
            env.total_hp_pool += h;
        }
    }
    for (w, h) in env.walls.iter_mut().zip(wall_hp) {
        w.hp = h;
        w.max_hp = h;
    }
    Ok(World {
        env,
        ids,
        walls,
        levels,
    })
}
impl DropOrder {
    // Round up to the first model boundary that is not before the requested instant.
    fn step(&self) -> u32 {
        (self.base.t * REQUEST_MS).div_ceil(STEP_MS)
    }
}

fn hundredths(hp: f32) -> i32 {
    (hp.max(0.) * 100.).round() as i32
}

// Samples describe the boundary before that step's deployments. The final
// state is appended if sampling was requested, even if the fight ended early.
fn sample(env: &BattleEngine, ids: &[u32], walls: &[u32]) -> Value {
    let actors: Vec<_> = env
        .units
        .iter()
        .filter(|u| u.alive)
        .map(|u| {
            let target = match u.target {
                TargetRef::None => Value::Null,
                TargetRef::Building(i) => json!(["building", ids[i]]),
                TargetRef::Wall(i) => json!(["wall", walls[i]]),
                TargetRef::Unit(id) => json!(["actor", id]),
            };
            json!([
                u.id,
                u.team,
                u.kind,
                (u.x * 512.).round() as i32,
                (u.y * 512.).round() as i32,
                hundredths(u.hp),
                hundredths(u.max_hp),
                target
            ])
        })
        .collect();
    json!({"step":env.tick,"actors":actors})
}

pub fn run(data: &[u8]) -> Result<Value, String> {
    if data.len() > 16 * 1024 * 1024 {
        return Err("document too large".into());
    }
    let req: Request = serde_json::from_slice(data).map_err(|e| e.to_string())?;
    let cat = catalog()?;
    let World {
        mut env,
        ids,
        walls,
        levels,
    } = prepare(&req, cat)?;
    let mut receipts = vec![];
    let mut trace = vec![];
    let mut damage = vec![];
    let mut samples = vec![];
    let mut previous: Vec<_> = env
        .buildings
        .iter()
        .map(|b| b.hp)
        .chain(env.walls.iter().map(|w| w.hp))
        .collect();
    let initial: Vec<_> = ids
        .iter()
        .chain(&walls)
        .zip(&previous)
        .map(|(id, hp)| json!([id, hundredths(*hp)]))
        .collect();
    let mut last = None;
    loop {
        if !req.sample_steps.is_empty()
            && (env.is_finished || req.sample_steps.get(samples.len()) == Some(&env.tick))
        {
            samples.push(sample(&env, &ids, &walls));
        }
        let state = (
            env.stars,
            env.destruction_pct,
            env.town_hall_destroyed,
            env.units
                .iter()
                .filter(|u| u.team == Team::Attacker && u.alive)
                .count(),
            env.traps.iter().filter(|t| t.triggered).count(),
        );
        if last != Some(state) || env.is_finished {
            trace.push(json!([
                env.tick, state.0, state.1, state.2, state.3, state.4
            ]));
            last = Some(state);
        }
        if env.is_finished {
            break;
        }
        while let Some(order) = req.cmd.get(receipts.len()) {
            let c = &order.c;
            if c.step() != env.tick {
                break;
            }
            let unit = &cat.troops[&c.d];
            let [hp, dps] = unit.levels[levels[&c.d]];
            if env.deploy_troop_count(unit.troop, c.x as f32 / 512., c.y as f32 / 512., 1) != 1 {
                return Err(format!("rejected deployment {}", receipts.len()));
            }
            let u = env.units.last_mut().ok_or("missing spawn")?;
            u.hp = hp as f32;
            u.max_hp = u.hp;
            u.base_dps = dps as f32;
            u.attack_speed_sec = unit.attack_ms as f32 / 1000.;
            u.damage_per_hit = u.base_dps * u.attack_speed_sec;
            receipts.push(json!({
                "orderTick":c.base.t, "step":env.tick, "unit":u.id, "data":c.d,
                "level":levels[&c.d]+1, "hp":hp, "dps":dps, "attackMs":unit.attack_ms,
                "x":(u.x*512.).round() as i32, "y":(u.y*512.).round() as i32
            }));
        }
        env.step(BattleAction::NoOp);
        let current = env
            .buildings
            .iter()
            .map(|b| b.hp)
            .chain(env.walls.iter().map(|w| w.hp));
        for ((id, old), new) in ids.iter().chain(&walls).zip(&mut previous).zip(current) {
            if *old != new {
                damage.push(json!([env.tick, id, hundredths(new)]));
                *old = new;
            }
        }
    }
    Ok(
        json!({"format":FORMAT,"native":false,"nativeCN":false,"model":"CoC-AI","stepMs":STEP_MS,"commandTickMs":REQUEST_MS,
        "stars":env.stars,"destruction":env.destruction_pct,"finalTick":env.tick,"scoreFinalized":env.is_finished,
        "commandCount":receipts.len(),"pendingCommands":req.cmd.len()-receipts.len(),"receipts":receipts,
        "traceColumns":["step","stars","destruction","townHallDestroyed","liveAttackers","trapsTriggered"],"trace":trace,
        "initialHp":initial,"hpColumns":["step","objectId","hpHundredths"],"hpChanges":damage,
        "actorColumns":["id","team","kind","x512","y512","hpHundredths","maxHpHundredths","target"],
        "samples":samples}),
    )
}

#[cfg(target_os = "android")]
mod bridge {
    use super::*;
    use std::ffi::{c_char, CString};

    #[no_mangle]
    pub extern "C" fn cn_model_init() -> i32 {
        if catalog().is_ok() {
            0
        } else {
            500
        }
    }

    // The serial C caller supplies a valid byte slice, five output words and an
    // empty pointer slot; the resulting JSON is released by cn_model_release.
    #[no_mangle]
    pub unsafe extern "C" fn cn_model_run(
        data: *const u8,
        len: usize,
        out: *mut i32,
        report: *mut *mut c_char,
    ) -> i32 {
        if data.is_null() || out.is_null() || report.is_null() || len == 0 || len > 16 * 1024 * 1024
        {
            return 400;
        }
        let attempt = std::panic::catch_unwind(|| -> Result<_, String> {
            let result = run(unsafe { std::slice::from_raw_parts(data, len) })?;
            let mut words = [0i32; 5];
            for (i, name) in [
                "finalTick",
                "commandCount",
                "stars",
                "destruction",
                "pendingCommands",
            ]
            .iter()
            .enumerate()
            {
                words[i] = result[*name]
                    .as_i64()
                    .and_then(|x| i32::try_from(x).ok())
                    .ok_or("invalid score")?;
            }
            let text = CString::new(result.to_string()).map_err(|e| e.to_string())?;
            Ok((words, text))
        });
        match attempt {
            Ok(Ok((words, text))) => {
                unsafe {
                    std::ptr::copy_nonoverlapping(words.as_ptr(), out, words.len());
                    *report = text.into_raw();
                }
                0
            }
            Ok(Err(_)) => 422,
            Err(_) => 500,
        }
    }
    #[no_mangle]
    pub unsafe extern "C" fn cn_model_release(ptr: *mut c_char) {
        if !ptr.is_null() {
            drop(unsafe { CString::from_raw(ptr) });
        }
    }
}
