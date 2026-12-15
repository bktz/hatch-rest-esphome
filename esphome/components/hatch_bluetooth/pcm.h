#pragma once

#include <cstddef>

namespace esphome::hatch_bluetooth {

// The sink supplies interleaved 16-bit stereo PCM. The writer and discard path
// also read in multiples of four, so a short write must end between frames.
constexpr size_t pcm_bytes(size_t bytes) { return bytes - bytes % 4; }

// A static FreeRTOS stream buffer reserves one byte to distinguish full from empty.
constexpr size_t pcm_storage_bytes(size_t capacity) { return pcm_bytes(capacity) + 1; }

}  // namespace esphome::hatch_bluetooth
