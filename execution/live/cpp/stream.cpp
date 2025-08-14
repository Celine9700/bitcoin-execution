// stream <instrument> buy|sell <size units> <start ms> key=value... [fault=kind:at ms:length ms]... < raw lines
// Works one parent order through a recorded book. Prints a line per order, then a summary.
#include "session.hpp"

#include <cstdio>
#include <iostream>
#include <map>
#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#endif

using namespace live;

int main(int argc, char** argv) try {
#ifdef _WIN32
    _setmode(_fileno(stdin), _O_BINARY);
#endif
    const std::vector<std::string> args(argv + 1, argv + argc);
    if (args.size() < 4 || (args[1] != "buy" && args[1] != "sell")) throw std::runtime_error("usage: stream <instrument> buy|sell <size> <start> ...");
    Settings s;
    s.buy = args[1] == "buy";
    const auto number = [](std::string_view x) {
