#pragma once
// Local x86-64 layouts. The Android runner verifies the entire APK input set
// before launch. Keep the upstream Windows and fast-tick paths on 19.32.4.
#if COC_CLIENT_BUILD == 190032005
#define LAYOUT(v4, v18) (v4)
#elif COC_CLIENT_BUILD == 190032019 && defined(__ANDROID__) && !defined(CLASH_FAST_TICKS) && !defined(CLASH_WINDOWS)
#define LAYOUT(v4, v18) (v18)
#else
#error Unsupported standalone client build or runtime flags
#endif

enum {
    OFFSET_READ_OBJECT                 = LAYOUT(0x12899c0, 0x128d140),
    OFFSET_READ_NUMBER                 = LAYOUT(0x12898d0, 0x128d050),
    OFFSET_READ_ARRAY                  = LAYOUT(0x1289970, 0x128d0f0),
    OFFSET_READ_BOOLEAN                = LAYOUT(0x1289920, 0x128d0a0),
    OFFSET_ALLOCATE_OBJECT             = LAYOUT(0x1920b20, 0x19254a0),
    OFFSET_FREE_OBJECT                 = LAYOUT(0x1920b00, 0x1925480),
    OFFSET_ALLOCATE_ARRAY              = LAYOUT(0x1920d10, 0x1925690),
    OFFSET_FREE_ARRAY                  = LAYOUT(0x1920ce0, 0x1925660),
    OFFSET_CONSTRUCT_ROOT              = LAYOUT(0x0fefd70, 0x0ff2680),
    OFFSET_PUBLISH_ROOT                = LAYOUT(0x1284d80, 0x1288500),
    OFFSET_DESCRIBE_TABLES             = LAYOUT(0x0fc7580, 0x0fc9e90),
    OFFSET_PARSE_CSV                   = LAYOUT(0x1282100, 0x1285880),
    OFFSET_REGISTER_TABLE              = LAYOUT(0x0f957e0, 0x0f980f0),
    OFFSET_LOOKUP_TABLE                = LAYOUT(0x0f95850, 0x0f98160),
    OFFSET_UPGRADE_TASK_GROUPS         = LAYOUT(0x0f96290, 0x0f98ba0),
    OFFSET_LINK_TABLE                  = LAYOUT(0x0f95a30, 0x0f98340),
    OFFSET_FINALIZE_TABLE              = LAYOUT(0x0f95a50, 0x0f98360),
    OFFSET_FINISH_REGISTRY             = LAYOUT(0x0f95a70, 0x0f98380),
    OFFSET_STRING_FROM_BYTES           = LAYOUT(0x1432580, 0x1435eb0),
    OFFSET_STRING_FROM_CSTR            = LAYOUT(0x14325c0, 0x1435ef0),
    OFFSET_DESTROY_STRING              = LAYOUT(0x1432480, 0x1435db0),
    OFFSET_PARSE_OBJECT                = LAYOUT(0x128c440, 0x128fbc0),
    OFFSET_SERIALIZE_NODE              = LAYOUT(0x128c370, 0x128faf0),
    OFFSET_CONSTRUCT_VILLAGE           = LAYOUT(0x10bab70, 0x10bd700),
    OFFSET_DESTROY_VILLAGE             = LAYOUT(0x10babe0, 0x10bd770),
    OFFSET_SET_LEVEL                   = LAYOUT(0x10bacf0, 0x10bd880),
    OFFSET_SET_CALENDAR                = LAYOUT(0x10bad20, 0x10bd8b0),
    OFFSET_SET_GLOBALS                 = LAYOUT(0x10bad50, 0x10bd8e0),
    OFFSET_CONSTRUCT_AVATAR            = LAYOUT(0x0e68370, 0x0e6b030),
    OFFSET_CREATE_COMMAND              = LAYOUT(0x0f08f90, 0x0f0be20),
    OFFSET_RESOLVE_DATA_ROW            = LAYOUT(0x0f95910, 0x0f98220),
#if COC_CLIENT_BUILD == 190032005
    OFFSET_CONSTRUCT_DISTRICT_PACKET   = 0x1113860,
    OFFSET_INIT_DISTRICT               = 0x1109850,
#endif
    OFFSET_SET_DIRECT_ATTACK           = LAYOUT(0x10de250, 0x10e12b0),
    OFFSET_CONSTRUCT_CONTEXT           = LAYOUT(0x115b920, 0x115ea70),
    OFFSET_DESTROY_CONTEXT             = LAYOUT(0x115ba30, 0x115eb80),
    OFFSET_LOAD_REPLAY                 = LAYOUT(0x115ef30, 0x1162050),
    OFFSET_STEP_CONTEXT                = LAYOUT(0x115caa0, 0x115fbf0),
    OFFSET_GET_SCORE_STARS             = LAYOUT(0x0e8d670, 0x0e90330),
    OFFSET_ENQUEUE                     = LAYOUT(0x0f0c9f0, 0x0f0f880),
    OFFSET_READ_COMMAND                = LAYOUT(0x0f0d470, 0x0f10300),
    OFFSET_GET_SLOTS                   = LAYOUT(0x1039fc0, 0x103ca10),
    OFFSET_SEED_CLOCK_LOADED           = LAYOUT(0x1ab8700, 0x1abd110),
    OFFSET_SEED_CLOCK_LATCH            = LAYOUT(0x1ab8708, 0x1abd118),
    OFFSET_SEED_CHECK                  = LAYOUT(0x128cf4f, 0x12906cf),
};
#undef LAYOUT
