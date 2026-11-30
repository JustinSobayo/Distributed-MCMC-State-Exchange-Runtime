#include "mcmc_runtime/protocol.hpp"
#include <cstring>
#include <string>
namespace mcmc_runtime {
std::uint32_t peek_payload_size(const std::uint8_t header[4]) {
  const std::uint32_t size = (std::uint32_t(header[0]) << 24) | (std::uint32_t(header[1]) << 16) |
                             (std::uint32_t(header[2]) << 8) | std::uint32_t(header[3]);
  if (size > MAX_FRAME_SIZE) throw ProtocolError("frame exceeds maximum size");
  return size;
}
std::vector<std::uint8_t> encode_frame(const nlohmann::json& message) {
  if (!message.is_object()) throw ProtocolError("protocol messages must be JSON objects");
  const std::string payload = message.dump();
  if (payload.size() > MAX_FRAME_SIZE) throw ProtocolError("frame exceeds maximum size");
  std::vector<std::uint8_t> frame(4 + payload.size());
  const auto size = static_cast<std::uint32_t>(payload.size());
  frame[0] = static_cast<std::uint8_t>(size >> 24);
  frame[1] = static_cast<std::uint8_t>(size >> 16);
  frame[2] = static_cast<std::uint8_t>(size >> 8);
  frame[3] = static_cast<std::uint8_t>(size);
  std::memcpy(frame.data() + 4, payload.data(), payload.size());
  return frame;
}
nlohmann::json decode_payload(const std::vector<std::uint8_t>& payload) {
  try {
    const auto decoded = nlohmann::json::parse(payload.begin(), payload.end());
    if (!decoded.is_object()) throw ProtocolError("protocol messages must be JSON objects");
    return decoded;
  } catch (const nlohmann::json::exception& exc) {
    throw ProtocolError(std::string("invalid JSON payload: ") + exc.what());
  }
}
}
