#include "mcmc_runtime/coordinator.hpp"
#include "mcmc_runtime/protocol.hpp"

#include <arpa/inet.h>
#include <netdb.h>
#include <poll.h>
#include <sys/socket.h>
#include <unistd.h>

#include <algorithm>
#include <chrono>
#include <cmath>
#include <fstream>
#include <iostream>
#include <map>
#include <random>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

namespace mcmc_runtime {
namespace {
using json = nlohmann::json;
using Clock = std::chrono::steady_clock;

struct Socket {
  int fd = -1;
  explicit Socket(int value = -1) : fd(value) {}
  Socket(const Socket&) = delete;
  Socket& operator=(const Socket&) = delete;
  Socket(Socket&& other) noexcept : fd(other.fd) { other.fd = -1; }
  Socket& operator=(Socket&& other) noexcept { if (this != &other) { if (fd >= 0) close(fd); fd = other.fd; other.fd = -1; } return *this; }
  ~Socket() { if (fd >= 0) close(fd); }
};
struct Worker {
  Socket socket;
  double temperature;
  json science;
};

void wait_fd(int fd, short events, Clock::time_point deadline) {
  const auto remaining = std::chrono::duration_cast<std::chrono::milliseconds>(deadline - Clock::now()).count();
  if (remaining <= 0) throw std::runtime_error("socket timeout");
  pollfd pfd{fd, events, 0};
  const int ready = poll(&pfd, 1, static_cast<int>(remaining));
  if (ready <= 0) throw std::runtime_error(ready == 0 ? "socket timeout" : "poll failed");
  if (pfd.revents & (POLLERR | POLLNVAL)) throw std::runtime_error("socket error");
}

void send_all(int fd, const std::vector<std::uint8_t>& bytes, Clock::time_point deadline) {
  std::size_t offset = 0;
  while (offset < bytes.size()) {
    wait_fd(fd, POLLOUT, deadline);
    const auto count = send(fd, bytes.data() + offset, bytes.size() - offset, 0);
    if (count <= 0) throw std::runtime_error("socket send failed");
    offset += static_cast<std::size_t>(count);
  }
}
std::vector<std::uint8_t> read_exact(int fd, std::size_t size, Clock::time_point deadline) {
  std::vector<std::uint8_t> result(size);
  std::size_t offset = 0;
  while (offset < size) {
    wait_fd(fd, POLLIN, deadline);
    const auto count = recv(fd, result.data() + offset, size - offset, 0);
    if (count <= 0) throw std::runtime_error("worker disconnected during frame");
    offset += static_cast<std::size_t>(count);
  }
  return result;
}
json read_message(int fd, Clock::time_point deadline) {
  const auto header = read_exact(fd, 4, deadline);
  const auto size = peek_payload_size(header.data());
  return decode_payload(read_exact(fd, size, deadline));
}
void write_message(int fd, const json& message, Clock::time_point deadline) {
  send_all(fd, encode_frame(message), deadline);
}
json command(Worker& worker, const json& message, Clock::time_point deadline) {
  write_message(worker.socket.fd, message, deadline);
  const auto reply = read_message(worker.socket.fd, deadline);
  if (reply.value("type", "") != "STATUS" || !reply.value("ok", false))
    throw std::runtime_error("worker command failed: " + reply.dump());
  return reply;
}
double finite_number(const json& object, const char* key) {
  if (!object.contains(key) || !object.at(key).is_number()) throw std::runtime_error(std::string("missing numeric ") + key);
  const double value = object.at(key).get<double>();
  if (!std::isfinite(value)) throw std::runtime_error(std::string("nonfinite ") + key);
  return value;
}
double milliseconds(Clock::time_point start) {
  return std::chrono::duration<double, std::milli>(Clock::now() - start).count();
}
void save_json(const std::filesystem::path& path, const json& value) {
  std::ofstream file(path);
  if (!file) throw std::runtime_error("cannot write " + path.string());
  file << value.dump(2) << '\n';
}

std::string padded_round(int round) {
  std::string s = std::to_string(round);
  if (s.size() < 5) s.insert(0, 5 - s.size(), '0');
  return s;
}

void dump_bed_snapshot(std::map<int, Worker>& workers, const Options& opt,
                       const std::filesystem::path& output_dir, int round,
                       Clock::time_point deadline) {
  const auto snap_dir = output_dir / "beds" / "snapshots";
  std::filesystem::create_directories(snap_dir);
  const std::string tag = "r" + padded_round(round);
  json entry = {{"round", round}, {"exchange_enabled", opt.exchange},
                {"cold_worker", json(nullptr)}, {"paths", json::object()}};
  int cold = -1;
  for (int id = 0; id < opt.replicas; ++id) {
    if (std::abs(workers.at(id).temperature - 1.0) < 1e-12) cold = id;
  }
  if (cold >= 0) entry["cold_worker"] = cold;

  if (opt.exchange) {
    if (cold < 0) return;
    const auto path = snap_dir / (tag + "_cold_bed.npy");
    const auto reply = command(workers.at(cold), {{"type", "SAVE_BED"}, {"path", path.string()}}, deadline);
    entry["paths"]["cold"] = reply.value("bed_path", path.string());
    entry["energy"] = reply.value("energy", json(nullptr));
  } else {
    for (int id = 0; id < opt.replicas; ++id) {
      const auto path = snap_dir / (tag + "_replica_" + std::to_string(id) + "_bed.npy");
      const auto reply = command(workers.at(id), {{"type", "SAVE_BED"}, {"path", path.string()}}, deadline);
      entry["paths"][std::to_string(id)] = reply.value("bed_path", path.string());
    }
  }
  std::ofstream index(snap_dir / "index.jsonl", std::ios::app);
  if (!index) throw std::runtime_error("cannot append beds/snapshots/index.jsonl");
  index << entry.dump() << '\n';
}
}  // namespace

int run_coordinator(const Options& opt) {
  if (opt.replicas < 2 || opt.temperatures.size() != static_cast<std::size_t>(opt.replicas) ||
      opt.rounds < 1 || opt.batch_n < 2 || opt.register_timeout_seconds < 1 || opt.round_timeout_seconds < 1)
    throw std::invalid_argument("invalid replica count, temperature count, rounds, batch size, or timeout");
  if (opt.save_beds_every_rounds < 0)
    throw std::invalid_argument("save_beds_every_rounds must be >= 0");
  if (opt.pairing != "neighbor_odd_even" && opt.pairing != "two_replica") throw std::invalid_argument("unsupported pairing");
  if (opt.pairing == "two_replica" && opt.replicas != 2) throw std::invalid_argument("two_replica requires two workers");
  for (double t : opt.temperatures) if (!std::isfinite(t) || t <= 0) throw std::invalid_argument("temperatures must be finite and positive");
  if (opt.exchange && std::count(opt.temperatures.begin(), opt.temperatures.end(), 1.0) != 1)
    throw std::invalid_argument("PT mode requires exactly one temperature 1.0");
  if (opt.problem != "synthetic" && opt.problem != "stancomb" && opt.problem != "glacier_crf") throw std::invalid_argument("unsupported problem");

  const auto output_dir = std::filesystem::absolute(opt.output_dir);
  std::filesystem::create_directories(output_dir);

  addrinfo hints{}; hints.ai_family = AF_INET; hints.ai_socktype = SOCK_STREAM; hints.ai_flags = AI_PASSIVE;
  addrinfo* raw = nullptr;
  if (getaddrinfo(opt.host.c_str(), std::to_string(opt.port).c_str(), &hints, &raw) != 0) throw std::runtime_error("cannot resolve bind host");
  Socket listener;
  for (auto* addr = raw; addr; addr = addr->ai_next) {
    Socket candidate(socket(addr->ai_family, addr->ai_socktype, addr->ai_protocol));
    if (candidate.fd < 0) continue;
    int one = 1; setsockopt(candidate.fd, SOL_SOCKET, SO_REUSEADDR, &one, sizeof(one));
    if (bind(candidate.fd, addr->ai_addr, addr->ai_addrlen) == 0 && listen(candidate.fd, opt.replicas) == 0) { listener = std::move(candidate); break; }
  }
  freeaddrinfo(raw);
  if (listener.fd < 0) throw std::runtime_error("cannot bind/listen");
  sockaddr_in bound{}; socklen_t bound_size = sizeof(bound);
  if (getsockname(listener.fd, reinterpret_cast<sockaddr*>(&bound), &bound_size) != 0) throw std::runtime_error("getsockname failed");
  const auto port = ntohs(bound.sin_port);
  std::cout << "PT_COORDINATOR_PORT=" << port << std::endl;

  std::map<int, Worker> workers;
  const auto register_deadline = Clock::now() + std::chrono::seconds(opt.register_timeout_seconds);
  while (workers.size() < static_cast<std::size_t>(opt.replicas)) {
    wait_fd(listener.fd, POLLIN, register_deadline);
    Socket client(accept(listener.fd, nullptr, nullptr));
    if (client.fd < 0) throw std::runtime_error("accept failed");
    const auto reg = read_message(client.fd, register_deadline);
    if (reg.value("type", "") != "REGISTER" || !reg.contains("replica_id") || !reg.at("replica_id").is_number_integer())
      throw std::runtime_error("invalid REGISTER");
    const int id = reg.at("replica_id").get<int>();
    const double temp = finite_number(reg, "temperature");
    if (id < 0 || id >= opt.replicas || workers.count(id) || temp <= 0) throw std::runtime_error("invalid or duplicate replica id/temperature");
    json science = { {"problem", reg.value("problem", json(nullptr))}, {"bed_shape", reg.value("bed_shape", json(nullptr))},
                     {"data_dir", reg.value("data_dir", json(nullptr))}, {"sigma_mc", reg.value("sigma_mc", json(nullptr))},
                     {"profile_hash", reg.value("profile_hash", json(nullptr))},
                     {"backend", reg.value("backend", "cpu")} };
    if (!science["problem"].is_string() || science["problem"] != opt.problem || !science["bed_shape"].is_array() ||
        science["bed_shape"].size() != 2) throw std::runtime_error("invalid science fingerprint");
    for (const auto& axis : science["bed_shape"]) if (!axis.is_number_integer() || axis.get<int>() < 1) throw std::runtime_error("invalid bed shape");
    if (opt.problem == "stancomb" && (science["data_dir"] != opt.data_dir ||
        !science["sigma_mc"].is_number() || science["sigma_mc"].get<double>() != opt.sigma_mc))
      throw std::runtime_error("REGISTER science does not match configured Stancomb inputs");
    if (opt.problem == "glacier_crf" && (science["data_dir"] != opt.data_dir ||
        science["profile_hash"] != opt.profile_hash || !science["sigma_mc"].is_number() ||
        science["sigma_mc"].get<double>() != opt.sigma_mc))
      throw std::runtime_error("REGISTER science does not match configured glacier profile");
    if (!workers.empty() && science != workers.begin()->second.science) throw std::runtime_error("worker science fingerprints disagree");
    write_message(client.fd, {{"type", "REGISTER_ACK"}, {"ok", true}}, register_deadline);
    workers.emplace(id, Worker{std::move(client), temp, science});
  }
  for (int id = 0; id < opt.replicas; ++id) {
    auto& worker = workers.at(id);
    const auto reply = command(worker, {{"type", "SET_TEMPERATURE"}, {"temperature", opt.temperatures.at(id)}}, Clock::now() + std::chrono::seconds(opt.round_timeout_seconds));
    worker.temperature = finite_number(reply, "temperature");
  }

  std::mt19937_64 rng(opt.seed);
  std::uniform_real_distribution<double> uniform(0.0, 1.0);
  json records = json::array();
  int attempts = 0, accepts = 0;
  std::map<std::string, int> attempts_edge, accepts_edge;
  for (int round = 0; round < opt.rounds; ++round) {
    const auto start = Clock::now();
    const auto deadline = start + std::chrono::seconds(opt.round_timeout_seconds);
    for (int id = 0; id < opt.replicas; ++id)
      write_message(workers.at(id).socket.fd, {{"type", "RUN_BATCH"}, {"n_iterations", opt.batch_n}, {"round", round}}, deadline);
    json energies = json::array(), before = json::array(), local = json::array(), cumulative = json::array();
    json accepted_batch = json::array(), attempted_batch = json::array(), compute = json::array();
    for (int id = 0; id < opt.replicas; ++id) {
      auto& worker = workers.at(id);
      const auto reply = read_message(worker.socket.fd, deadline);
      if (reply.value("type", "") != "STATUS" || !reply.value("ok", false)) throw std::runtime_error("RUN_BATCH failed: " + reply.dump());
      energies.push_back(finite_number(reply, "energy")); before.push_back(worker.temperature);
      local.push_back(reply.value("a_local", json(nullptr))); cumulative.push_back(reply.value("a_local_cumulative", json(nullptr)));
      accepted_batch.push_back(reply.value("accepted_this_batch", json(nullptr)));
      attempted_batch.push_back(reply.value("attempted_this_batch", json(nullptr)));
      compute.push_back(milliseconds(start));
    }
    json swaps = json::array(); bool swapped = false; json first = nullptr;
    if (opt.exchange) {
      std::vector<int> workers_by_temperature;
      workers_by_temperature.reserve(opt.replicas);
      for (int id = 0; id < opt.replicas; ++id) workers_by_temperature.push_back(id);
      std::sort(
          workers_by_temperature.begin(), workers_by_temperature.end(),
          [&workers](int lhs, int rhs) {
            const double left_temperature = workers.at(lhs).temperature;
            const double right_temperature = workers.at(rhs).temperature;
            return left_temperature == right_temperature
                       ? lhs < rhs
                       : left_temperature < right_temperature;
          });
      const int begin = opt.replicas == 2 ? 0 : round % 2;
      for (int rank = begin; rank + 1 < opt.replicas; rank += 2) {
        const int i = workers_by_temperature.at(rank);
        const int j = workers_by_temperature.at(rank + 1);
        auto& a = workers.at(i); auto& b = workers.at(j);
        const double temperature_i = a.temperature;
        const double temperature_j = b.temperature;
        const double log_ratio = (1.0 / temperature_i - 1.0 / temperature_j) *
                                 (energies[i].get<double>() - energies[j].get<double>());
        if (!std::isfinite(log_ratio)) throw std::runtime_error("nonfinite swap log ratio");
        const double p = log_ratio >= 0 ? 1.0 : std::exp(log_ratio), u = uniform(rng);
        const bool accepted = u == 0.0 || std::log(u) < std::min(0.0, log_ratio);
        const std::string edge = std::to_string(rank) + "-" + std::to_string(rank + 1);
        ++attempts; ++attempts_edge[edge];
        json detail = {{"i", i}, {"j", j}, {"rank_i", rank}, {"rank_j", rank + 1},
                       {"edge", edge}, {"temperature_i", temperature_i},
                       {"temperature_j", temperature_j}, {"log_ratio", log_ratio},
                       {"p_swap", p}, {"accepted", accepted}, {"u", u}};
        if (first.is_null()) first = detail;
        swaps.push_back(detail);
        if (accepted) {
          ++accepts; ++accepts_edge[edge]; swapped = true;
          const double ta = a.temperature, tb = b.temperature;
          a.temperature = finite_number(command(a, {{"type", "SET_TEMPERATURE"}, {"temperature", tb}}, deadline), "temperature");
          b.temperature = finite_number(command(b, {{"type", "SET_TEMPERATURE"}, {"temperature", ta}}, deadline), "temperature");
        }
      }
    }
    json after = json::array(), ids = json::array(); int cold = -1;
    for (int id = 0; id < opt.replicas; ++id) { ids.push_back(id); after.push_back(workers.at(id).temperature); if (std::abs(workers.at(id).temperature - 1.0) < 1e-12) cold = id; }
    json record = {{"round", round}, {"replica_ids", ids}, {"E", energies}, {"T_before", before}, {"T", after},
                   {"a_local", local}, {"a_local_cumulative", cumulative}, {"accepted_this_batch", accepted_batch},
                   {"attempted_this_batch", attempted_batch}, {"exchange_enabled", opt.exchange}, {"swap", swapped},
                   {"swaps", swaps}, {"cold_worker", cold < 0 ? json(nullptr) : json(cold)},
                   {"t_compute_ms", compute}, {"t_coord_ms", milliseconds(start)},
                   {"log_ratio", first.is_null() ? json(nullptr) : first["log_ratio"]},
                   {"p_swap", first.is_null() ? json(nullptr) : first["p_swap"]},
                   {"accepted", opt.replicas == 2 && !first.is_null() ? first["accepted"].get<bool>() : swapped},
                   {"u", first.is_null() ? json(nullptr) : first["u"]}};
    records.push_back(record);
    std::cout << "round=" << round << " E=" << energies.dump() << " T=" << after.dump() << " swap=" << swapped << std::endl;
    if (opt.save_beds && opt.save_beds_every_rounds > 0 &&
        ((round + 1) % opt.save_beds_every_rounds) == 0) {
      dump_bed_snapshot(workers, opt, output_dir, round, deadline);
    }
  }
  json bed_manifest = nullptr;
  if (opt.save_beds) {
    const auto beds_dir = output_dir / "beds";
    std::filesystem::create_directories(beds_dir);
    const auto dump_deadline = Clock::now() + std::chrono::seconds(opt.round_timeout_seconds);
    bed_manifest = json::object();
    bed_manifest["replicas"] = json::object();
    int cold_id = -1;
    for (int id = 0; id < opt.replicas; ++id) {
      if (std::abs(workers.at(id).temperature - 1.0) < 1e-12) cold_id = id;
    }
    bed_manifest["cold_worker"] = cold_id < 0 ? json(nullptr) : json(cold_id);
    for (int id = 0; id < opt.replicas; ++id) {
      auto& worker = workers.at(id);
      const auto path = beds_dir / ("replica_" + std::to_string(id) + "_bed.npy");
      const auto reply = command(worker, {{"type", "SAVE_BED"}, {"path", path.string()}}, dump_deadline);
      json entry = {{"path", reply.value("bed_path", path.string())},
                    {"temperature", worker.temperature},
                    {"energy", reply.value("energy", json(nullptr))},
                    {"bed_shape", reply.value("bed_shape", json(nullptr))}};
      bed_manifest["replicas"][std::to_string(id)] = entry;
      if (std::abs(worker.temperature - 1.0) < 1e-12) {
        const auto cold_path = beds_dir / "cold_bed.npy";
        const auto cold_reply = command(worker, {{"type", "SAVE_BED"}, {"path", cold_path.string()}}, dump_deadline);
        bed_manifest["cold_bed"] = cold_reply.value("bed_path", cold_path.string());
        bed_manifest["cold_energy"] = cold_reply.value("energy", json(nullptr));
      }
    }
    save_json(beds_dir / "manifest.json", bed_manifest);
    std::cout << "PT beds saved under " << beds_dir;
    if (bed_manifest.contains("cold_bed")) std::cout << "  cold=" << bed_manifest["cold_bed"];
    std::cout << std::endl;
  }

  for (auto& [id, worker] : workers) command(worker, {{"type", "SHUTDOWN"}}, Clock::now() + std::chrono::seconds(opt.round_timeout_seconds));
  json final_t = json::object(), by_edge = json::object(), accepted_by_edge = json::object(), rates = json::object();
  for (const auto& [id, worker] : workers) final_t[std::to_string(id)] = worker.temperature;
  for (const auto& [edge, count] : attempts_edge) { by_edge[edge] = count; accepted_by_edge[edge] = accepts_edge[edge]; rates[edge] = static_cast<double>(accepts_edge[edge]) / count; }
  json summary = {{"experiment_name", opt.experiment_name}, {"rounds", opt.rounds}, {"replicas", opt.replicas},
                  {"batch_n_iterations", opt.batch_n},
                  {"exchange_enabled", opt.exchange}, {"exchange_pairing", opt.pairing}, {"temperatures_initial", opt.temperatures},
                  {"swap_edge_basis", "temperature_rank"},
                  {"swap_attempts", attempts}, {"swap_accepts", accepts}, {"a_swap", attempts ? json(static_cast<double>(accepts) / attempts) : json(nullptr)},
                  {"swap_attempts_by_edge", by_edge}, {"swap_accepts_by_edge", accepted_by_edge}, {"a_swap_by_edge", rates},
                  {"final_temperatures", final_t}, {"cold_worker", records.back()["cold_worker"]}, {"beds", bed_manifest},
                  {"science", workers.begin()->second.science},
                  {"coordinator_rng", "std::mt19937_64"}, {"coordinator_seed", opt.seed}};
  save_json(output_dir / "summary.json", summary);
  save_json(output_dir / "round_metrics.json", records);
  std::cout << "PT DONE rounds=" << opt.rounds << " swap_attempts=" << attempts << " a_swap=" << summary["a_swap"] << std::endl;
  return 0;
}
}  // namespace mcmc_runtime
