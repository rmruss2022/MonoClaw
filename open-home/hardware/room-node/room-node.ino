// openhome room node — a fixed per-room BLE beacon that registers itself.
//
// WHY A BEACON AND NOT A SCANNER. The obvious design is the opposite: put a
// scanner in each room, let it watch for your phone and your ring, and report
// who it hears. That was measured on 2026-12-08 and it does not work here:
//
//   * The ring STOPS ADVERTISING while the phone holds its connection. A
//     14-second BlueZ scan from the Pi saw 15 distinct devices and the ring
//     was not one of them, while the phone was connected to it. A scanner
//     cannot see the ring precisely when the ring is in use.
//   * iPhones rotate their BLE address, so a scanner cannot follow a phone by
//     MAC either, and matching a rotating address is not something a $4 board
//     should be attempting.
//
// So the node advertises and the phone — which is already awake, already
// running the app, and already posting to /rooms/proximity — does the
// ranging. services/hub/src/proximity.ts was written expecting exactly this:
// "swapping in fixed per-room scanners later means only changing who calls
// report() — the room logic is identical".
//
// It also means this node needs no credentials to do its primary job. The
// Wi-Fi half exists only so it can register itself and say it is alive.
//
// Build:  ./build.sh            (then pass a port to upload)

#include <Arduino.h>
#include <WiFi.h>
#include <HTTPClient.h>
#include <BLE.h>

#include "node_config.h"

// A FIXED, SHARED service UUID — every room node advertises this same one.
//
// This single line is what makes presence survive the app being backgrounded,
// and it was measured on 2026-12-08: the hub held ring state that was ONE
// SECOND old (connected, streaming, battery fine) while room presence had zero
// entries, expired past its 15-minute TTL with nothing reported for over a
// quarter of an hour. The app was alive the whole time.
//
// The cause is an iOS rule, not a bug: a backgrounded app is only handed scan
// results for peripherals advertising a service UUID it NAMED UP FRONT in
// scanForPeripherals(withServices:). Pass nil — which is what the app did —
// and iOS returns nothing at all once you leave the foreground. Notifications
// from an already-connected peripheral are exempt, which is exactly why the
// ring looked perfectly healthy while the room went dark. Two different
// mechanisms, one of them silently switched off.
//
// Keep this byte-identical to OH_ROOM_SERVICE_UUID in apps/mobile/src/ring/ble.ts.
#define OH_ROOM_SERVICE_UUID "9ee692c8-13e4-41cf-baa0-a9a6828ff6e3"

static String bleMac;        // our advertised address: the id the phone reports
static String token;         // hub session, re-fetched on 401
static uint32_t lastBeat = 0;

// ---------------------------------------------------------------- BLE ----
static void startBeacon() {
  BLE.begin(NODE_NAME);

  // A FIXED transmit power is the whole ballgame. RSSI is only a distance
  // proxy if the transmitter's output never changes — if power varies, the
  // phone reads a node moving closer and further while it sits in a socket,
  // and the hub's hysteresis dutifully follows it between rooms.
  // dBm, not an esp_pwr_lvl_t. The enum constants are small integers too, so
  // passing one compiles and silently sets a nonsense power.
  BLE.setPower(0);

  bleMac = BLE.getAddress().toString().c_str();
  bleMac.toLowerCase();

  // ---- the advertisement PDU: 31 octets, and all of them are spoken for ----
  //
  //   flags                      3
  //   complete 128-bit UUID     18   <- the only thing iOS can filter on
  //   manufacturer data          8
  //                            ---
  //                             29   (2 spare)
  //
  // The Complete Local Name moved OUT of this packet and into the scan
  // response, and it had to: 18 octets for the UUID plus 16 for
  // "oh-node-living" is 34 before the flags are counted. The library skips an
  // overflowing field WITH A WARNING AND CARRIES ON, so had the name stayed
  // here the UUID would simply have been dropped and the node would advertise,
  // register, heartbeat and look entirely healthy while being invisible to the
  // one scan that matters. The payload is printed below for exactly that
  // reason — a budget you did not verify is a budget you do not have.
  BLEAdvertisementData adv;
  adv.setFlags(BLEAdvFlag::GeneralDisc | BLEAdvFlag::BrEdrNotSupported);
  adv.addServiceUUID(BLEUUID(OH_ROOM_SERVICE_UUID));

  // WHICH node this is, carried in a field that survives a background scan.
  // iOS reduces the advertisement dictionary it hands a backgrounded app and
  // the Complete Local Name is the first casualty, so identity cannot live in
  // the name — the name is for humans reading a debug log. Three octets of the
  // BLE address are plenty to tell two nodes apart, and the phone resolves the
  // suffix back to the full id against the hub's own beacon list.
  //
  // Parsed out of the formatted string rather than the raw address bytes on
  // purpose: esp_bd_addr_t byte order has bitten this project before, and the
  // string is the same thing the hub is keyed by, so if they ever disagree the
  // string is the one that is right.
  uint8_t mfg[4];
  mfg[0] = 0x02;                                   // payload version
  for (int i = 0; i < 3; i++) {
    mfg[1 + i] = (uint8_t)strtoul(bleMac.substring(9 + i * 3, 11 + i * 3).c_str(), nullptr, 16);
  }
  // 0xFFFF is the "no registered company" id, which is the honest choice for
  // a one-off rather than squatting on someone else's.
  adv.setManufacturerData(0xFFFF, mfg, sizeof(mfg));

  // ---- the scan response PDU: a second 31 octets, free, for the name ----
  // Delivered on a foreground scan and ignored on a background one, which maps
  // exactly onto who needs it: people debugging, not the ranging code.
  BLEAdvertisementData scanResp;
  scanResp.setName(NODE_NAME);

  BLEAdvertising a = BLE.getAdvertising();
  a.setAdvertisementData(adv);
  a.setScanResponseData(scanResp);
  a.setScanResponse(true);
  // MILLISECONDS, not the 0.625 ms BLE units the raw HCI command takes --
  // handing this 0x01E0 expecting 300 ms would quietly give 480.
  // Slow enough to be cheap, fast enough that a phone walking between rooms
  // gets several samples before the hub's hysteresis has to decide.
  a.setInterval(300, 350);
  a.start();

  Serial.printf("[ble] advertising as %s, addr %s\n", NODE_NAME, bleMac.c_str());
  Serial.printf("[ble] room: %s   service: %s\n", ROOM_NAME, OH_ROOM_SERVICE_UUID);
  Serial.printf("[ble] adv payload %u/31 bytes:", (unsigned)adv.length());
  for (size_t i = 0; i < adv.length(); i++) Serial.printf(" %02x", adv.data()[i]);
  Serial.printf("\n[ble] scanrsp payload %u/31 bytes\n", (unsigned)scanResp.length());
  // The UUID is 16 of those bytes. If the count comes back under 29 something
  // was skipped and the node is NOT discoverable in the background.
  if (adv.length() < 29) {
    Serial.println("[ble] *** ADVERTISEMENT TRUNCATED - background presence will NOT work ***");
  }
  Serial.printf("[ble] node id suffix advertised: %02x%02x%02x\n", mfg[1], mfg[2], mfg[3]);
}

// --------------------------------------------------------------- Wi-Fi ---
static bool wifiUp() {
  if (WiFi.status() == WL_CONNECTED) return true;
  WiFi.mode(WIFI_STA);
  WiFi.setSleep(false);          // a sleeping STA makes the heartbeat erratic
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  uint32_t t0 = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - t0 < 20000) delay(200);
  if (WiFi.status() != WL_CONNECTED) return false;
  Serial.printf("[wifi] %s  ip %s  rssi %d\n", WIFI_SSID,
                WiFi.localIP().toString().c_str(), WiFi.RSSI());
  return true;
}

// ---------------------------------------------------------------- hub ----
// The hub accepts `Authorization: Bearer` as well as its cookie, explicitly
// for native clients whose cookie jars mangle a manual Cookie header. That is
// the right door for a microcontroller.
static bool login() {
  HTTPClient http;
  http.begin(String(HUB_URL) + "/login");
  http.addHeader("Content-Type", "application/x-www-form-urlencoded");
  http.addHeader("Accept", "application/json");
  String body = "password=" + String(HUB_PASSWORD);
  int code = http.POST(body);
  String resp = code > 0 ? http.getString() : "";
  http.end();
  if (code != 200) { Serial.printf("[hub] login HTTP %d\n", code); return false; }
  int i = resp.indexOf("\"token\":\"");
  if (i < 0) { Serial.println("[hub] no token in login reply"); return false; }
  int j = resp.indexOf('"', i + 9);
  token = resp.substring(i + 9, j);
  Serial.println("[hub] authenticated");
  return token.length() > 0;
}

static int post(const String &path, const String &json) {
  HTTPClient http;
  http.begin(String(HUB_URL) + path);
  http.addHeader("Content-Type", "application/json");
  http.addHeader("Authorization", "Bearer " + token);
  int code = http.POST(json);
  http.end();
  // One retry after a refresh. A hub restart invalidates the token, and a
  // node that needs a power cycle to notice is a node you stop trusting.
  if (code == 401 || code == 302) {
    if (login()) {
      HTTPClient h2;
      h2.begin(String(HUB_URL) + path);
      h2.addHeader("Content-Type", "application/json");
      h2.addHeader("Authorization", "Bearer " + token);
      code = h2.POST(json);
      h2.end();
    }
  }
  return code;
}

// Self-registration is the feature. hardware/openhome-pod-mesh.md lists
// "Plug in → it joins. Zero-config onboarding." as a requirement, and the
// beacon id the phone will report is this node's BLE address — which the node
// is the only thing that knows. So it tells the hub, rather than a human
// copying a MAC into a form.
// ONE payload builder. The first version of this file had registerBeacon()
// include speakerId and heartbeat() leave it out, and because the hub's
// setBeacon REPLACES the record rather than merging it, the first heartbeat
// silently deleted the speakerId the registration had just set. Sixty seconds
// after boot the node quietly forgot which speaker its room owns, and nothing
// anywhere reported an error.
//
// Two code paths that must produce the same payload will drift. There is now
// one.
static String beaconJson() {
  String j = String("{\"id\":\"") + bleMac + "\",\"room\":\"" + ROOM_NAME +
             "\",\"name\":\"" + NODE_NAME + "\"";
  if (strlen(SPEAKER_ID)) j += String(",\"speakerId\":\"") + SPEAKER_ID + "\"";
  j += "}";
  return j;
}

// Self-registration is the feature. hardware/openhome-pod-mesh.md lists
// "Plug in -> it joins. Zero-config onboarding." as a requirement, and the
// beacon id the phone will report is this node's BLE address -- which the
// node is the only thing that knows. So it tells the hub, rather than a human
// copying a MAC into a form.
static bool registerBeacon() {
  int code = post("/rooms/beacons", beaconJson());
  Serial.printf("[hub] register %s -> HTTP %d\n", bleMac.c_str(), code);
  return code == 200;
}

static void heartbeat() {
  int code = post("/rooms/beacons", beaconJson());
  Serial.printf("[hub] heartbeat -> %d   wifi %d dBm   up %lus\n",
                code, WiFi.RSSI(), millis() / 1000);
}

// ---------------------------------------------------------------- main ---
void setup() {
  Serial.begin(115200);
  delay(300);
  Serial.println("\n=== openhome room node ===");
  Serial.printf("room: %s   node: %s\n", ROOM_NAME, NODE_NAME);

  // BLE first and unconditionally. Presence must keep working through a Wi-Fi
  // outage or a hub reboot — the phone can range a beacon that has no network
  // at all, and the registration is only needed once.
  startBeacon();

  if (wifiUp()) {
    if (login()) registerBeacon();
  } else {
    Serial.println("[wifi] offline — still advertising, will register later");
  }
}

void loop() {
  if (millis() - lastBeat > HEARTBEAT_MS) {
    lastBeat = millis();
    if (wifiUp()) {
      if (token.length() == 0) login();
      if (token.length()) heartbeat();
    }
  }
  delay(250);
}
