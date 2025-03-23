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
    CHECK(e.ts == 17 && !e.snapshot && e.bids.empty() && e.asks.size() == 2);
    CHECK((e.asks[1] == Level{1002, 200000000}));
    for (const char* bad : {R"({"instId":"ETH-USDT","action":"update","ts":"17","asks":[],"bids":[]})",
                            R"({"instId":"BTC-USDT","action":"other","ts":"17","asks":[],"bids":[]})",
                            R"({"instId":"BTC-USDT","action":"update","ts":"17","asks":[],"bids":[]} )",
                            R"({"instId":"BTC-USDT","action":"update","ts":"17","asks":[["0","1","1"]],"bids":[]})",
                            R"({"instId":"BTC-USDT","action":"update","ts":"17","asks":[["1")"})
        CHECK(throws([&] { p.parse(bad, e); }));
}

template <template <bool> class Side>
void book() {
    Book<Side> b;
    b.apply(ev(1, true, {{999, 5}, {998, 7}}, {{1001, 4}, {1003, 6}}));
    CHECK(b.valid() && b.mid2() == 2000);
    // Buy 7: 4 at 1001 and 3 at 1003. Sell 6: 5 at 999 and 1 at 998.
    auto f = walk(b.asks, 7);
    CHECK(f.filled == 7 && f.notional == 4 * 1001 + 3 * 1003);
    f = walk(b.bids, 6);
    CHECK(f.filled == 6 && f.notional == 5 * 999 + 998);
    f = walk(b.asks, 50);  // shortfall is reported, not hidden
    CHECK(f.filled == 10);
    b.apply(ev(2, false, {{999, 0}, {997, 0}}, {{1002, 9}}));  // delete best, delete absent, insert
    CHECK(b.bids.best().px == 998 && walk(b.asks, 5).notional == 4 * 1001 + 1002);
    b.apply(ev(3, false, {{1001, 1}}, {}));
    CHECK(!b.valid());  // locked
    b.apply(ev(4, true, {{10, 1}}, {{11, 1}}));
    CHECK(b.valid() && b.mid2() == 21 && depth(b.bids) == 1);  // a snapshot replaces everything
}

static void clock_rules() {
    for (const bool strict : {false, true}) {
        std::vector<Signal> signals;
        std::vector<Execution> fills;
        auto s = [&](const Signal& x) { signals.push_back(x); };
        auto x = [&](const Execution& y) { fills.push_back(y); };
        Config c;
        c.order = 2, c.delays = {50}, c.waits = {50, 1050}, c.strict = strict;
        Sampler<FlatSide, decltype(s), decltype(x)> sampler(c, s, x);
        const i64 t = 70'000;
        sampler.on_event(ev(1000, true, {{999, 9}}, {{1001, 9}}));
        sampler.on_event(ev(t - 50, false, {}, {{1001, 0}, {1003, 9}}));  // exactly at the signal cutoff
        sampler.on_event(ev(t - 50, false, {}, {{1003, 0}, {1005, 9}}));  // same time, later in the file
        sampler.on_event(ev(t + 50, false, {}, {{1005, 0}, {1007, 9}}));  // exactly at arrival
        CHECK(fills.empty() || fills.back().t < t || strict);              // not complete yet
        sampler.on_event(ev(t + 60, false, {}, {{1007, 0}, {1009, 9}}));
        const auto& last = signals.back();
        CHECK(last.t == t && last.warm && last.source_ts == (strict ? 1000 : t - 50));
        CHECK(last.ask == (strict ? 1001 : 1005));
        CHECK(fills.back().t == t && fills.back().wait == 50);
        CHECK(fills.back().buy[0].notional == 2 * (strict ? 1005 : 1007));
        CHECK(fills.back().buy[1].filled == 1 && fills.back().sell[0].notional == 2 * 999);
        CHECK(throws([&] { sampler.on_event(ev(t, false, {}, {})); }));  // time reversal
        CHECK(!signals.front().warm);
    }
    auto none = [](const auto&) {};
    Config c;
    c.delays = {0};
    Sampler<FlatSide, decltype(none), decltype(none)> sampler(c, none, none);
    CHECK(throws([&] { sampler.on_event(ev(1, false, {{1, 1}}, {{2, 1}})); }));  // update before snapshot
}

static void random_books() {
    std::mt19937_64 rng(7);
    Book<FlatSide> flat;
    Book<MapSide> map;
    auto pick = [&](i64 lo, i64 hi) { return std::uniform_int_distribution<i64>(lo, hi)(rng); };
    auto all = [](const auto& side) {
        std::vector<Level> out;
        side.visit([&](const Level& x) { out.push_back(x); return true; });
        return out;
    };
    for (int i = 0; i < 20000; ++i) {
        Event e = ev(i, pick(0, 500) == 0, {}, {});
        for (i64 k = pick(0, 8); k > 0; --k) e.bids.push_back({pick(900, 1000), pick(0, 3)});
        for (i64 k = pick(0, 8); k > 0; --k) e.asks.push_back({pick(1001, 1100), pick(0, 3)});
        flat.apply(e);
        map.apply(e);
        if (all(flat.bids) != all(map.bids) || all(flat.asks) != all(map.asks)) {
            CHECK(!"books diverged");
            return;
        }
    }
}

int main() {
    numbers();
    lines();
    book<FlatSide>();
    book<MapSide>();
    clock_rules();
    random_books();
    std::printf(failures ? "%d failures\n" : "all engine tests passed\n", failures);
    return failures != 0;
}
