// Hand-calculated cases plus a randomized comparison of the two book versions.
#include "book.hpp"

#include <cstdio>
#include <random>

using namespace replay;

static int failures = 0;
#define CHECK(x) \
    do { if (!(x)) { ++failures; std::printf("FAILED line %d: %s\n", __LINE__, #x); } } while (0)

template <class F>
bool throws(F&& f) {
    try { f(); } catch (const std::exception&) { return true; }
    return false;
}

static Event ev(i64 ts, bool snap, std::vector<Level> bids, std::vector<Level> asks) {
    return {ts, snap, std::move(asks), std::move(bids)};
}

static void numbers() {
    CHECK(parse_decimal("86522.5", 1) == 865225);
    CHECK(parse_decimal("86526", 1) == 865260);
    CHECK(parse_decimal("1.138e-05", 8) == 1138);
    CHECK(parse_decimal("0.0", 8) == 0);
    CHECK(parse_decimal("0.35535284", 8) == 35535284);
    for (const char* bad : {"", ".", "-1", "1.2.3", "1e", "abc", "99999999999999999999"})
        CHECK(throws([&] { parse_decimal(bad, 8); }));
    CHECK(throws([] { parse_decimal("0.05", 1); }));  // finer than a tick
}

static void lines() {
    LineParser p("BTC-USDT");
    Event e;
    p.parse(R"({"instId":"BTC-USDT","action":"update","ts":"17","asks":[["100.1","0","0"],["100.2","2","1"]],"bids":[]})", e);
