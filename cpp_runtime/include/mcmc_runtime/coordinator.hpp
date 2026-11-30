#pragma once
#include <cstdint>
#include <filesystem>
#include <string>
#include <vector>
namespace mcmc_runtime {
struct Options {
  std::string host = "127.0.0.1";
  std::uint16_t port = 0;
  int replicas = 2;
  std::vector<double> temperatures{1.0, 2.0};
  int rounds = 5;
  int batch_n = 11;
  bool exchange = true;
  std::string pairing = "neighbor_odd_even";
  std::string problem = "synthetic";
  std::string data_dir;
  double sigma_mc = 3.0;
  std::string profile_hash;
  std::string experiment_name = "cpp_pt";
  std::filesystem::path output_dir = "results/cpp_coord_synthetic";
  std::uint64_t seed = 1333;
  int register_timeout_seconds = 1800;
  int round_timeout_seconds = 600;
  // Ask Python workers to write beds under output_dir/beds/ before SHUTDOWN.
  bool save_beds = true;
  // 0 = final dump only; >0 also dumps beds every N rounds under beds/snapshots/.
  int save_beds_every_rounds = 0;
};
int run_coordinator(const Options& options);
}
