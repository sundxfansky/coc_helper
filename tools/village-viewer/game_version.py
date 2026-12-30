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

INTL_190032022 = {
    "apk_version": "19.32.21",
    "apk_version_code": 190032022,
    "apk_sha256": "e6c57f1b88a34ecb6e331440cbdc62101e30f8f3c7958e89d7d293b91e1612ce",
    "content_version": "19.32.20",
    "fingerprint_sha": "0efeb9b9ff26c81b58912044faabbff9f6f66577",
}

INTERNATIONAL = INTL_190032022
INTL_RELEASES = (INTL_190032019, INTL_190032022)


def input_source(release):
    source = dict(release, apk_version_code=str(release["apk_version_code"]))
    source["content_root_sha1"] = source.pop("fingerprint_sha")
    return source


# The two patches have identical season tables, including future Season 5.
# Preserve the selected offline event independently of the last bundled row.
ACTIVE_SEASONAL_DEFENSE = {"19.32.18": "Season4", "19.32.21": "Season4"}

# Select once before importing the viewer. The upstream preparation CLI keeps
# its original PROVENANCE even when the new viewer is running.
VIEWER_RELEASE = PROVENANCE
