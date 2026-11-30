#include "mcmc_runtime/protocol.hpp"
#include <stdexcept>
#include <cstdint>
#include <vector>
int main() {
  using namespace mcmc_runtime;
  const auto frame = encode_frame({{"type", "GET_STATUS"}});
  const std::vector<std::uint8_t> golden = {0, 0, 0, 21, '{', '"', 't', 'y', 'p', 'e', '"', ':', '"', 'G', 'E', 'T', '_', 'S', 'T', 'A', 'T', 'U', 'S', '"', '}'};
  if (frame != golden) throw std::runtime_error("golden frame differs from Python");
  if (peek_payload_size(frame.data()) != 21) throw std::runtime_error("wrong decoded length");
  if (decode_payload({frame.begin() + 4, frame.end()}) != nlohmann::json{{"type", "GET_STATUS"}})
    throw std::runtime_error("wrong decoded payload");
  bool rejected = false;
  try { const std::uint8_t oversized[4] = {0, 16, 0, 1}; peek_payload_size(oversized); }
  catch (const ProtocolError&) { rejected = true; }
  if (!rejected) throw std::runtime_error("oversized frame was accepted");
}
