// Hermes overlay: OTA/voice uses CONFIG_OTA_URL (Hermes bridge xiaozhi endpoints).
// StackChan World app and avatar WebSocket use M5 cloud (stackChan/ws), not the bridge.
#include "utils/secret_logic/secret_logic.h"
#include <string>

namespace secret_logic {

// Same host as hal_account.cpp / hal_app_center.cpp
static constexpr const char* kM5StackChanServerUrl = "http://47.113.125.164:12800";

std::string get_server_url()
{
    return kM5StackChanServerUrl;
}

// generate_auth_token / generate_handshake_token: secret_logic_m5_auth.cpp

}  // namespace secret_logic
