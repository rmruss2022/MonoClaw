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

  BLEAdvertisementData adv;
  adv.setFlags(BLEAdvFlag::GeneralDisc | BLEAdvFlag::BrEdrNotSupported);
  adv.setName(NODE_NAME);
  // 0xFFFF is the "no registered company" id, which is the honest choice for
  // a one-off rather than squatting on someone else's.
  uint8_t mfg[3] = {0x4F, 0x48, 0x01};   // 'O','H', version
  adv.setManufacturerData(0xFFFF, mfg, sizeof(mfg));

  BLEAdvertising a = BLE.getAdvertising();
  a.setAdvertisementData(adv);
  // MILLISECONDS, not the 0.625 ms BLE units the raw HCI command takes --
  // handing this 0x01E0 expecting 300 ms would quietly give 480.
  // Slow enough to be cheap, fast enough that a phone walking between rooms
  // gets several samples before the hub's hysteresis has to decide.
  a.setInterval(300, 350);
  a.start();

  Serial.printf("[ble] advertising as %s, addr %s\n", NODE_NAME, bleMac.c_str());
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
