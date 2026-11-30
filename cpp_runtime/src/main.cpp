#include "mcmc_runtime/coordinator.hpp"
#include <exception>
#include <iostream>
#include <sstream>
#include <stdexcept>
int main(int argc, char** argv) {
  mcmc_runtime::Options opt;
  try {
    for (int i = 1; i < argc; ++i) {
      const std::string flag = argv[i];
      if (flag == "--help") {
        std::cout << "pt_coordinator --host HOST --port PORT --replicas N --temperatures T1,T2,... --rounds N --batch-n N --exchange|--no-exchange --pairing neighbor_odd_even|two_replica --output-dir DIR [--seed N] [--problem synthetic|stancomb|glacier_crf] [--register-timeout SECONDS] [--round-timeout SECONDS] [--save-beds|--no-save-beds] [--save-beds-every-rounds N]\n";
        return 0;
      }
      if (flag == "--exchange") { opt.exchange = true; continue; }
      if (flag == "--no-exchange") { opt.exchange = false; continue; }
      if (flag == "--save-beds") { opt.save_beds = true; continue; }
      if (flag == "--no-save-beds") { opt.save_beds = false; continue; }
      if (i + 1 >= argc) throw std::invalid_argument("missing value for " + flag);
      const std::string value = argv[++i];
      if (flag == "--host") opt.host = value;
      else if (flag == "--port") { const auto port = std::stoul(value); if (port > 65535) throw std::invalid_argument("invalid port"); opt.port = static_cast<std::uint16_t>(port); }
      else if (flag == "--replicas") opt.replicas = std::stoi(value);
      else if (flag == "--rounds") opt.rounds = std::stoi(value);
      else if (flag == "--batch-n") opt.batch_n = std::stoi(value);
      else if (flag == "--pairing") opt.pairing = value;
      else if (flag == "--problem") opt.problem = value;
      else if (flag == "--data-dir") opt.data_dir = value;
      else if (flag == "--sigma-mc") opt.sigma_mc = std::stod(value);
      else if (flag == "--profile-hash") opt.profile_hash = value;
      else if (flag == "--experiment-name") opt.experiment_name = value;
      else if (flag == "--output-dir") opt.output_dir = value;
      else if (flag == "--seed") opt.seed = std::stoull(value);
      else if (flag == "--register-timeout") opt.register_timeout_seconds = std::stoi(value);
      else if (flag == "--round-timeout") opt.round_timeout_seconds = std::stoi(value);
      else if (flag == "--save-beds-every-rounds") opt.save_beds_every_rounds = std::stoi(value);
      else if (flag == "--temperatures") {
        opt.temperatures.clear(); std::istringstream stream(value); std::string token;
        while (std::getline(stream, token, ',')) opt.temperatures.push_back(std::stod(token));
      } else throw std::invalid_argument("unknown option " + flag);
    }
    return mcmc_runtime::run_coordinator(opt);
  } catch (const std::exception& exc) { std::cerr << "pt_coordinator: " << exc.what() << '\n'; return 1; }
}
