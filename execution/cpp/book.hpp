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
constexpr std::size_t kDepth = 5;

struct Level {
    i64 px;
    i64 qty;
    bool operator==(const Level&) const = default;
};

struct Event {
    i64 ts{};
    bool snapshot{};
    std::vector<Level> asks, bids;
};

// "0.0012", "1.138e-05" and "86526" become exact integers. Anything that does
// not fit the declared number of digits is an error, never rounded.
inline i64 parse_decimal(std::string_view s, int digits) {
    i64 value = 0;
    int exponent = digits;
    std::size_t i = 0;
    bool any = false, point = false;
    for (; i < s.size() && s[i] != 'e' && s[i] != 'E'; ++i) {
        if (s[i] == '.' && !point) {
            point = true;
            continue;
        }
        if (s[i] < '0' || s[i] > '9') throw std::runtime_error("bad number");
