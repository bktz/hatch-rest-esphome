#pragma once
// Reading what the original firmware kept in the settings store under its namespace (stock_store.h), on the device.
// Opened for reading only: nothing of it is written, and a Hatch without the namespace is not given one.
#include "stock_store.h"
#include <nvs.h>
#include <cstdint>
#include <string>

namespace esphome::hatch_web {

struct StockRead {
  nvs_handle_t handle{0};
  bool open() { return nvs_open(stock::NAMESPACE, NVS_READONLY, &handle) == ESP_OK; }
  void close() { nvs_close(handle); }
  bool text(const char *key, std::string &out) {
    size_t size = 0;
    if (nvs_get_str(handle, key, nullptr, &size) != ESP_OK || size == 0 || size > 256) return false;
    std::string buffer(size, '\0');
    if (nvs_get_str(handle, key, buffer.data(), &size) != ESP_OK) return false;
    out.assign(buffer.c_str());
    return true;
  }
  // A number of whatever width the original chose for it; one below zero reads as zero.
  bool number(const char *key, uint64_t &out) {
    uint64_t u64 = 0;
    if (nvs_get_u64(handle, key, &u64) == ESP_OK) { out = u64; return true; }
    uint32_t u32 = 0;
    if (nvs_get_u32(handle, key, &u32) == ESP_OK) { out = u32; return true; }
    uint8_t u8 = 0;
    if (nvs_get_u8(handle, key, &u8) == ESP_OK) { out = u8; return true; }
    uint16_t u16 = 0;
    if (nvs_get_u16(handle, key, &u16) == ESP_OK) { out = u16; return true; }
    int64_t i64 = 0;
    if (nvs_get_i64(handle, key, &i64) == ESP_OK) { out = i64 < 0 ? 0 : static_cast<uint64_t>(i64); return true; }
    int32_t i32 = 0;
    if (nvs_get_i32(handle, key, &i32) == ESP_OK) { out = i32 < 0 ? 0 : static_cast<uint64_t>(i32); return true; }
    int8_t i8 = 0;
    if (nvs_get_i8(handle, key, &i8) == ESP_OK) { out = i8 < 0 ? 0 : static_cast<uint64_t>(i8); return true; }
    int16_t i16 = 0;
    if (nvs_get_i16(handle, key, &i16) == ESP_OK) { out = i16 < 0 ? 0 : static_cast<uint64_t>(i16); return true; }
    return false;
  }
};

}  // namespace esphome::hatch_web
