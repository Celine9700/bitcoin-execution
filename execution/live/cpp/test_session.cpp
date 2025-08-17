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

// A calm book, refilled every 100 ms: 5 to buy at 101 and 5 at 102, the same to sell at 99 and 98.
std::vector<Event> calm(i64 ms, i64 top = 5, bool refill = true) {
    std::vector<Event> out;
    for (i64 t = 0; t <= ms; t += 100) {
        if (t == 0) out.push_back(snapshot(kStart, {{101, top}, {102, 5}}, {{99, top}, {98, 5}}));
        else if (refill) out.push_back({kStart + t, false, {{101, top}, {150, t}}, {{99, top}}});
        else out.push_back({kStart + t, false, {{150, t}}, {}});
    }
    return out;
}

std::vector<Event> wild(unsigned seed, i64 ms) {
    std::mt19937 rng(seed);
    const auto pick = [&](i64 a, i64 b) { return a + static_cast<i64>(rng() % static_cast<unsigned>(b - a + 1)); };
    std::vector<Event> out;
    i64 mid = 10'000;
    for (i64 t = 0; t <= ms; t += pick(0, 60)) {
        mid += pick(-1, 1);
        Event e{kStart + t, out.empty() || pick(0, 200) == 0, {}, {}};
        if (e.snapshot || pick(0, 3) == 0) {
            e.snapshot = true;
            for (i64 k = 1; k <= 6; ++k) e.asks.push_back({mid + k, pick(1, 40)}), e.bids.push_back({mid - k, pick(1, 40)});
        } else {
            e.asks.push_back({mid + pick(4, 9), pick(0, 40)});
            e.bids.push_back({mid - pick(4, 9), pick(0, 40)});
        }
        out.push_back(e);
    }
    return out;
}

Result run(const Settings& s, const std::vector<Event>& events) {
    Session session(s);
    for (const auto& e : events) session.on_event(e);
