/*
 * SPDX-FileCopyrightText: 2026 M5Stack Technology CO LTD
 *
 * SPDX-License-Identifier: MIT
 */
#pragma once

#include <optional>
#include <string>
#include <string_view>

namespace rsa_crypto {

// RSA-OAEP with SHA-256 (matches StackChan app RsaUtil / server utility.RSADecrypt).
std::optional<std::string> encrypt_oaep_sha256_base64(std::string_view pem_public_key,
                                                      std::string_view plaintext);

}  // namespace rsa_crypto
