#include "fish_viewer/HDF5Adapter.hpp"

#include <filesystem>
#include <fstream>
#include <iostream>
#include <stdexcept>

int main(int argc, char **argv) {
  if (argc != 3) {
    std::cerr << "Usage: export-measurements "
              << "<input.h5> <output.json>\n";

    return 1;
  }

  try {
    const std::filesystem::path input = argv[1];
    const std::filesystem::path output = argv[2];

    const auto measurement = fish_viewer::HDF5Adapter::fromFile(input);

    std::ofstream stream(output);

    if (!stream) {
      throw std::runtime_error("Failed to open output: " + output.string());
    }

    stream << measurement.dump(2) << '\n';

    if (!stream) {
      throw std::runtime_error("Failed to write output: " + output.string());
    }

  } catch (const std::exception &e) {
    std::cerr << e.what() << '\n';
    return 1;
  }

  return 0;
}
