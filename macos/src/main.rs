//! Headless test harness. All game logic is supplied by the existing coc-engine library.
use coc_engine::*;
use serde_json::{json, Value};
use std::io::{self, Read};
fn run() -> Result<Value, String> {
    let armies = get_preset_armies();
    if std::env::args().nth(1).as_deref() == Some("catalog") {
        let preset = &get_preset_layouts()[0];
        let mut modes = serde_json::Map::new();
        for b in &preset.buildings {
            modes
                .entry(format!("{:?}", b.building_id))
                .or_insert(json!(b.mode));
        }
        return Ok(json!({"armies":armies,"modes":modes}));
    }
    let mut raw = String::new();
    io::stdin()
        .read_to_string(&mut raw)
        .map_err(|e| e.to_string())?;
    #[cfg(feature = "cn-model")]
    if std::env::args().nth(1).as_deref() == Some("cn-model") {
        return mac_check::cn_model::run(raw.as_bytes());
    }
    mac_check::score(&raw)
}
fn main() {
    match run() {
        Ok(v) => println!("{v}"),
        Err(e) => {
            eprintln!("{e}");
            std::process::exit(2)
        }
    }
}
