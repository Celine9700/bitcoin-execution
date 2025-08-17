#include "session.hpp"

#include <cstdio>
#include <random>

using namespace live;
using replay::Level;

namespace {

int failures = 0;
#define EXPECT(x) \
    if (!(x)) ++failures, std::printf("FAILED line %d: %s\n", __LINE__, #x)

constexpr i64 kStart = 1'000'000;

Event snapshot(i64 ts, std::vector<Level> asks, std::vector<Level> bids) { return {ts, true, std::move(asks), std::move(bids)}; }
