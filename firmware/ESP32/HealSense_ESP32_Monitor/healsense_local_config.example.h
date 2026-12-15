/**
 * Copy to healsense_local_config.h in this sketch directory.
 * The destination is ignored by Git; keep Wi-Fi/device secrets there.
 * SSID values are matched literally; do not pad them with leading or trailing spaces.
 *
 * Requires Arduino-ESP32 3.2+ for domain-validated PEAP/MSCHAPv2.
 * A null enterprise CA uses the ESP-IDF default certificate bundle.
 * If eduroam uses a private CA, set eapCaCertificate to its PEM text.
 */

#ifndef HEALSENSE_LOCAL_CONFIG_H
#define HEALSENSE_LOCAL_CONFIG_H

#define ENABLE_WIFI_UPLOAD 1

static const WifiNetworkProfile WIFI_NETWORKS[] = {
  {"HOTSPOT", "YOUR_HOTSPOT_SSID", "YOUR_HOTSPOT_PASSWORD",
   WifiAuthType::PERSONAL, nullptr, nullptr, nullptr, nullptr, nullptr},
  {"EDUROAM1", "YOUR_EDUROAM_SSID_CASE_A", nullptr,
   WifiAuthType::PEAP_MSCHAPV2, "YOUR_OUTER_IDENTITY", "YOUR_USERNAME",
   "YOUR_PASSWORD", "YOUR_RADIUS_SERVER_DOMAIN", nullptr},
  {"EDUROAM2", "YOUR_EDUROAM_SSID_CASE_B", nullptr,
   WifiAuthType::PEAP_MSCHAPV2, "YOUR_OUTER_IDENTITY", "YOUR_USERNAME",
   "YOUR_PASSWORD", "YOUR_RADIUS_SERVER_DOMAIN", nullptr},
  {"BACKUP", "YOUR_BACKUP_SSID", "YOUR_BACKUP_PASSWORD",
   WifiAuthType::PERSONAL, nullptr, nullptr, nullptr, nullptr, nullptr}
};

static const char* API_BASE = "http://YOUR_LAN_IP:5000";
static const char* API_ROOT_CA = nullptr;
static const char* TELEMETRY_PATH = "/api/v1/telemetry";
static const char* DEVICE_ID = "ESP32-001";
static const char* PATIENT_ID = "P001";
static const char* API_KEY = "YOUR_DEVICE_API_KEY";

#endif
