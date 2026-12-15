//! Shared score harness for the macOS CLI and the optional Android control backend.
use coc_engine::*;
use serde::Deserialize;
use serde_json::{json, Value};

#[derive(Deserialize)]
struct Event {
    tick: u32,
    action: BattleAction,
}
#[derive(Deserialize)]
struct HpProfile {
    buildings: Vec<u32>,
    walls: Vec<u32>,
}
#[derive(Deserialize)]
struct Case {
    hp: Option<HpProfile>,
    layout: VillageLayout,
    army: usize,
    events: Vec<Event>,
}
pub fn score(raw: &str) -> Result<Value, String> {
    let c: Case = serde_json::from_str(raw).map_err(|e| e.to_string())?;
    if c.events.windows(2).any(|w| w[0].tick > w[1].tick)
        || c.events.iter().any(|e| e.tick >= MAX_TICKS)
    {
        return Err("invalid time".into());
    }
    let layout = &c.layout;
    if layout
        .buildings
        .iter()
        .filter(|b| b.building_id == BuildingId::TownHall)
        .count()
        != 1
        || layout.traps.len() > 255
        || layout.buildings.len() > 1936
        || layout.walls.len() > 325
    {
        return Err("Invalid TH18 object counts".into());
    }
    let stats = validate_layout(layout);
    if !stats.is_valid {
        return Err(stats.errors.join("; "));
    }
    let armies = get_preset_armies();
    let mut env = BattleEngine::new(layout, armies.get(c.army).ok_or("army")?);
    // Test harness only: use data at tick zero; no changes to CoC-AI mechanics.
    let mut coverage = None;
    if let Some(hp) = &c.hp {
        if hp.buildings.len() != env.buildings.len()
            || hp.walls.len() != env.walls.len()
            || hp
                .buildings
                .iter()
                .chain(&hp.walls)
                .any(|&v| v == 0 || v > 1000000)
        {
            return Err("invalid HP profile".into());
        }
        let mut changed_buildings = 0;
        let mut changed_walls = 0;
        let original_pool = env.total_hp_pool;
        env.total_hp_pool = 0.0;
        for ((b, src), &v) in env
            .buildings
            .iter_mut()
            .zip(&layout.buildings)
            .zip(&hp.buildings)
        {
            if b.instance_id != src.instance_id || b.building_id != src.building_id {
                return Err("building order mismatch".into());
            }
            if b.max_hp != v as f32 {
                changed_buildings += 1;
            }
            b.hp = v as f32;
            b.max_hp = b.hp;
            if b.counts_for_destruction {
                env.total_hp_pool += b.hp;
            }
        }
        for ((w, pos), &v) in env.walls.iter_mut().zip(&layout.walls).zip(&hp.walls) {
            if (w.tile_x, w.tile_y) != *pos {
                return Err("wall order mismatch".into());
            }
            if w.max_hp != v as f32 {
                changed_walls += 1;
            }
            w.hp = v as f32;
            w.max_hp = w.hp;
        }
        coverage = Some(
            json!({"building_count":hp.buildings.len(),"wall_count":hp.walls.len(),
          "buildings_changed":changed_buildings,"walls_changed":changed_walls,
          "original_scorable_hp":original_pool,"scorable_hp":env.total_hp_pool,
          "wall_hp":hp.walls.iter().sum::<u32>()}),
        );
    }
    let mut i = 0;
    let mut rejected = Vec::new();
    let mut history = vec![json!([0, 0, 0, false, 0])];
    let mut last = (0, 0, false, 0usize);
    while !env.is_finished && env.tick < MAX_TICKS {
        while i < c.events.len() && c.events[i].tick == env.tick {
            if !env.apply_action(c.events[i].action.clone()) {
                rejected.push(i + 1);
            }
            i += 1;
        }
        env.step(BattleAction::NoOp);
        let state = (
            env.destruction_pct,
            env.stars,
            env.town_hall_destroyed,
            env.walls.iter().filter(|w| w.destroyed).count(),
        );
        if state != last || env.is_finished {
            history.push(json!([env.tick, state.0, state.1, state.2, state.3]));
            last = state;
        }
    }
    let mut output = json!({"trace":history,"stars":env.stars,"pct":env.destruction_pct,"ticks":env.tick,"rejected":rejected,"unreached":c.events.len()-i,"processed":i,"destroyed":env.destroyed_scorable_buildings,"total":env.total_scorable_buildings});
    if let Some(value) = coverage {
        output["hp_applied"] = value;
    }
    Ok(output)
}

// Only the non-native CoC-AI control uses this entry point. It accepts our
// case schema, never a vendor replay. The caller owns both buffers.
#[cfg(target_os = "android")]
#[no_mangle]
/// # Safety
/// `data` must contain `len` bytes and `out` must have space for five i32s.
pub unsafe extern "C" fn control_score(data: *const u8, len: usize, out: *mut i32) -> i32 {
    if data.is_null() || out.is_null() || len == 0 || len > 16 * 1024 * 1024 {
        return 400;
    }
    let result = std::panic::catch_unwind(|| -> Result<[i32; 5], String> {
        let bytes = unsafe { std::slice::from_raw_parts(data, len) };
        let raw = std::str::from_utf8(bytes).map_err(|e| e.to_string())?;
        let score = score(raw)?;
        if score["rejected"] != json!([]) {
            return Err("rejected action".into());
        }
        let read = |key: &str| {
            score[key]
                .as_i64()
                .and_then(|v| i32::try_from(v).ok())
                .ok_or_else(|| key.to_owned())
        };
        Ok([
            read("ticks")?,
            read("processed")?,
            read("stars")?,
            read("pct")?,
            read("unreached")?,
        ])
    });
    match result {
        Ok(Ok(values)) => {
            unsafe {
                std::ptr::copy_nonoverlapping(values.as_ptr(), out, values.len());
            }
            0
        }
        Ok(Err(_)) => 422,
        Err(_) => 500,
    }
}

#[cfg(feature = "cn-model")]
pub mod cn_model;
