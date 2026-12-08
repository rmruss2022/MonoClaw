// Copy to node_config.h and fill in. node_config.h is gitignored.
#pragma once
#define WIFI_SSID    "YOUR_SSID"
#define WIFI_PASS    "YOUR_WIFI_PASSWORD"
#define HUB_URL      "http://openhome.local:4700"
#define HUB_PASSWORD "YOUR_HOME_PASSPHRASE"

// Which room this node physically lives in. This is the only thing that
// should differ between nodes besides the name.
//
// MATCH AN EXISTING ROOM NAME EXACTLY, CASE INCLUDED. The hub groups rooms by
// the literal string, so registering "living room" beside an existing
// "Living Room" beacon creates TWO rooms for one physical room and presence
// splits between them. Check GET /rooms first.
#define ROOM_NAME    "Living Room"
#define NODE_NAME    "oh-node-living"
// Optional: the speaker this room implies, so "play here" knows where to send
// audio. Leave empty if there isn't one.
#define SPEAKER_ID   ""

#define HEARTBEAT_MS (60UL * 1000UL)
