#pragma once
#include <cstdint>
#include <stdexcept>
#include <vector>
#include <nlohmann/json.hpp>
namespace mcmc_runtime {
constexpr std::uint32_t MAX_FRAME_SIZE = 1'048'576;
class ProtocolError : public std::runtime_error {
 public:
  using std::runtime_error::runtime_error;
};
std::vector<std::uint8_t> encode_frame(const nlohmann::json& message);
nlohmann::json decode_payload(const std::vector<std::uint8_t>& payload);
std::uint32_t peek_payload_size(const std::uint8_t header[4]);
}
