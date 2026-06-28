/*
 * Strong M5 cloud auth for Avatar WebSocket and BLE handshake.
 * Overrides weak stubs in secret_logic.cpp when Hermes overlay is enabled.
 */
#include "utils/secret_logic/secret_logic.h"
#include "utils/secret_logic/rsa_crypto.h"

#include <esp_log.h>
#include <esp_mac.h>
#include <esp_random.h>
#include <sys/time.h>
#include <cstring>
#include <cstdio>
#include <string>

#if __has_include("m5_rsa_keys.h")
#include "m5_rsa_keys.h"
#define STACKCHAN_HAS_M5_RSA_KEYS 1
#else
#define STACKCHAN_HAS_M5_RSA_KEYS 0
#endif

static const char* kTag = "secret_logic_m5";

namespace {

bool pem_is_configured(const char* pem)
{
    return pem != nullptr && pem[0] != '\0' && strstr(pem, "REPLACE_WITH") == nullptr;
}

std::string factory_mac12_upper()
{
    uint8_t mac[6] = {};
    esp_read_mac(mac, ESP_MAC_EFUSE_FACTORY);
    char buf[13] = {};
    snprintf(buf, sizeof(buf), "%02X%02X%02X%02X%02X%02X", mac[0], mac[1], mac[2], mac[3], mac[4], mac[5]);
    return std::string(buf);
}

std::string random_alnum(std::size_t len)
{
    static constexpr char kChars[] =
        "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789";
    std::string out;
    out.reserve(len);
    for (std::size_t i = 0; i < len; ++i) {
        out.push_back(kChars[esp_random() % (sizeof(kChars) - 1)]);
    }
    return out;
}

}  // namespace

namespace secret_logic {

std::string generate_auth_token()
{
#if !STACKCHAN_HAS_M5_RSA_KEYS
    ESP_LOGE(kTag,
             "m5_rsa_keys.h missing: copy overlays/hermes/m5_rsa_keys.h.example to "
             "overlays/hermes/m5_rsa_keys.h and add M5 PEM keys");
    return {};
#else
    if (!pem_is_configured(kM5ServerPublicKeyPem)) {
        ESP_LOGE(kTag, "kM5ServerPublicKeyPem still has REPLACE_WITH placeholder in m5_rsa_keys.h");
        return {};
    }
    const std::string mac = factory_mac12_upper();
    const std::string random_part = random_alnum(mac.size());
    const time_t now                = time(nullptr);
    const std::string plain =
        mac + "|" + random_part + "|" + std::to_string(static_cast<long long>(now));

    auto token = rsa_crypto::encrypt_oaep_sha256_base64(kM5ServerPublicKeyPem, plain);
    if (!token) {
        ESP_LOGE(kTag, "failed to build WebSocket Authorization token");
        return {};
    }
    ESP_LOGI(kTag, "auth token ok for mac %s", mac.c_str());
    return *token;
#endif
}

std::string generate_handshake_token(std::string_view data)
{
#if !STACKCHAN_HAS_M5_RSA_KEYS
    ESP_LOGE(kTag, "m5_rsa_keys.h missing; cannot encrypt BLE handshake");
    return {};
#else
    if (!pem_is_configured(kM5BlePublicKeyPem)) {
        ESP_LOGE(kTag, "kM5BlePublicKeyPem still has REPLACE_WITH placeholder in m5_rsa_keys.h");
        return {};
    }
    const std::string mac   = factory_mac12_upper();
    const std::string plain = mac + std::string(data);

    auto token = rsa_crypto::encrypt_oaep_sha256_base64(kM5BlePublicKeyPem, plain);
    if (!token) {
        ESP_LOGE(kTag, "failed to build BLE handshake token");
        return {};
    }
    return *token;
#endif
}

}  // namespace secret_logic
