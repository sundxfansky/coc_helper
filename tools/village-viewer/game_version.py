"""Identity of the local game-data build supported by the viewer."""

PROVENANCE = {
    "apk_version": "19.32.4",
    "apk_version_code": 190032005,
    "apk_sha256": "99b5441d2a85602801d3eedb14f37240641716f6e295c1c8a8dac5809d210bb0",
    "content_version": "19.32.2",
    "fingerprint_sha": "0f8af5ebc59dc7b88f884643c1fb8b57928113d6",
}

# Data and standalone input support, NOT compatible with the 19.32.4 bridge.
INTL_190032019 = {
    "apk_version": "19.32.18",
    "apk_version_code": 190032019,
    "apk_sha256": "69b2c31a008045f46fd456de1313cd4ba273383c71d273460929e0339920e768",
    "content_version": "19.32.15",
    "fingerprint_sha": "3277b8ec47ace6e09596a4c7f0cd16acce518dca",
}

# Active event selection is separate from APK provenance and its pinned hash fields.
# This build bundles Season 5 early; Season 4 is the live selection.
ACTIVE_SEASONAL_DEFENSE = {"19.32.18": "Season4"}

# Select once before importing the viewer. The upstream preparation CLI keeps
# its original PROVENANCE even when the new viewer is running.
VIEWER_RELEASE = PROVENANCE
