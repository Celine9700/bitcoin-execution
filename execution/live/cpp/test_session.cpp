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
    return session.finish();
}

Settings plan(i64 size, i64 duration, i64 slices) {
    Settings s;
    s.size = size, s.start = kStart + 1000, s.duration = duration, s.slices = slices;
    return s;
}

void partial_fills_and_deadline() {
    // 12 wanted, 5 shown at the limit price. Each order takes 5 or what is left, and the rest is cancelled.
    const Result r = run(plan(12, 10'000, 1), calm(30'000));
    EXPECT(r.orders.size() == 3 && r.done == 12);
    EXPECT(r.orders[0].state == Order::partial && r.orders[0].qty == 12 && r.orders[0].done_qty == 5);
    EXPECT(r.orders[2].state == Order::filled && r.orders[2].done_qty == 2);
    EXPECT(r.position == 12 && r.cash == -12 * 101);
    // Seen at 50 ms, back at 100 ms: the next order cannot leave before the first one's outcome is known.
    EXPECT(r.orders[0].known_ts == r.orders[0].sent_ts + 100 && r.orders[1].sent_ts > r.orders[0].known_ts);

    // Nothing for sale at the limit. The deadline leaves a visible shortfall and no late order.
    auto events = calm(30'000);
    for (std::size_t i = 1; i < events.size(); ++i) events[i].asks = {{101, i % 2 ? 0 : 1}};
    Settings s = plan(1000, 5'000, 5);
    const Result short_fill = run(s, events);
    EXPECT(short_fill.done < 1000 && short_fill.done == short_fill.position);
    EXPECT(short_fill.orders.back().sent_ts < s.start + s.duration);

    // Nobody refills 101, so its 5 can only be bought once however many orders ask for it.
    const Result once = run(plan(12, 10'000, 1), calm(30'000, 5, false));
    EXPECT(once.done == 5 && once.orders.size() > 3 && once.orders[1].state == Order::unfilled);

    s = plan(12, 10'000, 1);
    s.buy = false;
    const Result sold = run(s, calm(30'000));
    EXPECT(sold.position == -12 && sold.cash == 12 * 99);
}

void sweep_accepts_a_worse_price_only_near_the_deadline() {
    std::vector<Event> events;  // prices large enough for 10 bp to matter
    for (i64 t = 0; t <= 30'000; t += 100) events.push_back(snapshot(kStart + t, {{10'001, 1}, {10'009, 100}}, {{9'999, 1}}));
    Settings s = plan(200, 10'000, 1);
    const Result r = run(s, events);
    for (const Order& o : r.orders) {
        const bool late = o.sent_ts >= s.start + s.duration - s.sweep;
        EXPECT(o.limit == (late ? 10'011 : 10'001));
        EXPECT(o.done_qty == std::min<i64>(o.qty, late ? 101 : 1));
    }
    EXPECT(r.done == 200);
}

void limits() {
    Settings s = plan(40, 10'000, 1);
    s.max_order = 3;
    s.opening_position = 4;
    s.max_position = 11;
    const Result r = run(s, calm(30'000));
    EXPECT(r.position == 11 && r.done == 7 && r.limited_ticks > 0);
    for (const Order& o : r.orders) EXPECT(o.qty <= 3);
    s.buy = false;  // the same limit applies below zero: 4 down to -11
    EXPECT(run(s, calm(30'000)).position == -11);
}

void faults_one_at_a_time() {
    const auto events = calm(30'000);
    Settings s = plan(20, 20'000, 20);
    const Result clean = run(s, events);
    EXPECT(clean.done == 20 && clean.books_agree && clean.resubscribes == 0);
