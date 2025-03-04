// Exact-integer order book replay for OKX 400-level depth files.
#pragma once
#include <algorithm>
#include <array>
#include <charconv>
#include <cmath>
#include <cstdint>
#include <deque>
#include <functional>
#include <limits>
#include <map>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>

namespace replay {

using i64 = std::int64_t;

constexpr int kPriceDigits = 1;  // price tick 0.1
constexpr int kSizeDigits = 8;   // size unit 1e-8 of a coin (spot) or of a contract (swap)
