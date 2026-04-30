// schedule <instrument> <signals file> <scenario>...   < raw order book lines   > one csv row per simulated order
// scenario   name:size units:order delay ms:position limit units
// signals    "<slot ms> <buy waits 0|1> <sell waits 0|1>" per line. A slot without a line does not wait.
// The order book reader is release 1's, unchanged.
#include "../../execution/cpp/book.hpp"

#include <cstdio>
#include <fstream>
#include <iostream>
#include <sstream>
#include <unordered_map>
#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#endif

using namespace replay;

namespace {

constexpr i64 kSlot = 5000, kSlots = 60, kSlices = 30, kFeedDelay = 50, kMaxAge = 1000;
constexpr i64 kLimitBp = 1, kLastLimitBp = 10, kDay = 86'400'000;
constexpr i64 kFirst = 300'000, kLast = kDay - 600'000;  // the first and last start within a day

struct Scenario {
