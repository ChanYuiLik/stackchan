/*
 * SPDX-FileCopyrightText: 2026 M5Stack Technology CO LTD
 *
 * SPDX-License-Identifier: MIT
 */
#include "rsa_crypto.h"

#include <esp_log.h>
#include <mbedtls/base64.h>
#include <mbedtls/ctr_drbg.h>
#include <mbedtls/entropy.h>
#include <mbedtls/pk.h>
#include <vector>

static const char* kTag = "rsa_crypto";

namespace rsa_crypto {

std::optional<std::string> encrypt_oaep_sha256_base64(std::string_view pem_public_key,
                                                      std::string_view plaintext)
{
    if (pem_public_key.empty()) {
        ESP_LOGE(kTag, "public key PEM is empty");
        return std::nullopt;
    }
    if (plaintext.empty()) {
        ESP_LOGE(kTag, "plaintext is empty");
        return std::nullopt;
    }

    mbedtls_pk_context pk;
    mbedtls_entropy_context entropy;
    mbedtls_ctr_drbg_context ctr_drbg;
    mbedtls_pk_init(&pk);
    mbedtls_entropy_init(&entropy);
    mbedtls_ctr_drbg_init(&ctr_drbg);

    std::optional<std::string> result;
    const std::string pers = "stackchan_rsa";

    int ret = mbedtls_ctr_drbg_seed(&ctr_drbg, mbedtls_entropy_func, &entropy,
                                    reinterpret_cast<const unsigned char*>(pers.data()), pers.size());
    if (ret != 0) {
        ESP_LOGE(kTag, "ctr_drbg_seed failed: -0x%04x", -ret);
        goto cleanup;
    }

    ret = mbedtls_pk_parse_public_key(&pk, reinterpret_cast<const unsigned char*>(pem_public_key.data()),
                                      pem_public_key.size() + 1);
    if (ret != 0) {
        ESP_LOGE(kTag, "pk_parse_public_key failed: -0x%04x", -ret);
        goto cleanup;
    }

    if (!mbedtls_pk_can_do(&pk, MBEDTLS_PK_RSA)) {
        ESP_LOGE(kTag, "PEM is not an RSA public key");
        goto cleanup;
    }

    {
        const size_t out_len = mbedtls_pk_get_len(&pk);
        std::vector<unsigned char> cipher(out_len);
        size_t olen = 0;

        ret = mbedtls_pk_encrypt(&pk, reinterpret_cast<const unsigned char*>(plaintext.data()), plaintext.size(),
                                 cipher.data(), &olen, cipher.size(), mbedtls_ctr_drbg_random, &ctr_drbg,
                                 MBEDTLS_RSA_PKCS_V21, MBEDTLS_MD_SHA256);
        if (ret != 0) {
            ESP_LOGE(kTag, "pk_encrypt failed: -0x%04x", -ret);
            goto cleanup;
        }

        size_t b64_len = 0;
        ret = mbedtls_base64_encode(nullptr, 0, &b64_len, cipher.data(), olen);
        if (ret != MBEDTLS_ERR_BASE64_BUFFER_TOO_SMALL) {
            ESP_LOGE(kTag, "base64 size query failed: -0x%04x", -ret);
            goto cleanup;
        }

        std::string encoded(b64_len, '\0');
        ret = mbedtls_base64_encode(reinterpret_cast<unsigned char*>(encoded.data()), encoded.size(), &b64_len,
                                    cipher.data(), olen);
        if (ret != 0) {
            ESP_LOGE(kTag, "base64_encode failed: -0x%04x", -ret);
            goto cleanup;
        }

        while (!encoded.empty() && encoded.back() == '\0') {
            encoded.pop_back();
        }
        while (!encoded.empty() && encoded.back() == '\n') {
            encoded.pop_back();
        }
        result = std::move(encoded);
    }

cleanup:
    mbedtls_pk_free(&pk);
    mbedtls_ctr_drbg_free(&ctr_drbg);
    mbedtls_entropy_free(&entropy);
    return result;
}

}  // namespace rsa_crypto
