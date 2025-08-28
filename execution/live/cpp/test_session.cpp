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

    s.faults = {{Fault::duplicate, kStart + 5000, 0}};
    Result r = run(s, events);
    EXPECT(r.duplicates == 1 && r.gaps == 0 && r.done == 20 && r.books_agree);

    s.faults = {{Fault::drop, kStart + 5000, 0}};
    r = run(s, events);
    EXPECT(r.gaps == 1 && r.recoveries == 1 && r.resubscribes == 1 && r.done == 20 && r.books_agree);

    // The gap is seen at 5150. The snapshot leaves at 5350 and is lost too, so the client asks again.
    s.faults = {{Fault::drop, kStart + 5000, 0}, {Fault::drop, kStart + 5301, 0}};
    r = run(s, events);
    EXPECT(r.resubscribes >= 1 && r.recoveries >= 1 && r.done == 20 && r.books_agree);
    s.faults = {{Fault::drop, kStart + 5000, 0}, {Fault::drop, kStart + 5350, 0}};
    r = run(s, events);
    EXPECT(r.resubscribes == 2 && r.recoveries == 1 && r.done == 20 && r.books_agree);

    // Data keeps its place in the queue but arrives late: the client must stop on age alone.
    s.faults = {{Fault::stall, kStart + 5000, 4000}};
    r = run(s, events);
    EXPECT(r.halted_ticks[int(Halt::stale)] > 0 && r.gaps == 0 && r.done == 20 && r.books_agree);
    for (const Order& o : r.orders) EXPECT(o.sent_ts <= kStart + 5000 - 100 + s.max_age || o.sent_ts >= kStart + 9000);

    s = plan(40, 20'000, 40);  // an order every 500 ms, so one would be due before the data looks old
    s.faults = {{Fault::cut, kStart + 5250, 3000}};
    r = run(s, events);
    EXPECT(r.halted_ticks[int(Halt::no_book)] > 0 && r.recoveries == 1 && r.done == 40 && r.books_agree);
    for (const Order& o : r.orders) EXPECT(o.sent_ts <= kStart + 5250 || o.sent_ts >= kStart + 8250);
}

void unknown_outcome_blocks_new_orders() {
    // The order leaves at 1100 (first tick with a book and slice 1 due), matches at 1150 or so, and the line drops
    // before the report. Until it is known, nothing else may be sent.
    Settings s = plan(20, 20'000, 20);
    const i64 sent = run(s, calm(30'000)).orders.front().sent_ts;
    s.faults = {{Fault::cut, sent + 60, 4000}};
    const Result r = run(s, calm(30'000));
    EXPECT(r.orders[0].done_qty == 1 && r.orders[0].known_ts == sent + 60 + 4000);
    EXPECT(r.orders[1].sent_ts >= r.orders[0].known_ts && r.done == 20);

    // Cut before it reaches the exchange: it must come back unfilled, never as a late surprise.
    s.faults = {{Fault::cut, sent + 20, 4000}};
    const Result lost = run(s, calm(30'000));
    EXPECT(lost.orders[0].state == Order::unfilled && lost.done == 20);
}

template <class F>
bool refuses(F&& change) {
    Settings s = plan(1, 1000, 1);
    change(s);
    try {
        Session session(s);
    } catch (const std::runtime_error&) {
        return true;
    }
    return false;
}

void found_in_review() {
    const auto events = calm(30'000);
    // No limit set, and a holding on the other side: the room to trade must not overflow.
    for (const bool buy : {true, false}) {
        Settings s = plan(3, 5'000, 1);
        s.buy = buy, s.opening_position = buy ? -1 : 1;
        EXPECT(run(s, events).position == (buy ? 2 : -2));
    }

    // The very first snapshot is lost.
    Settings s = plan(20, 20'000, 20);
    s.faults = {{Fault::drop, kStart, 0}};
    Result r = run(s, events);
    EXPECT(r.resubscribes == 1 && r.recoveries == 1 && r.done == 20 && r.books_agree);

    // A snapshot or a backlog sent before the line dropped must not arrive during or after the outage.
    s.start = kStart + 100, s.feed_delay = 1000;
    s.faults = {{Fault::cut, kStart + 500, 3000}};
    r = run(s, events);
    EXPECT(!r.orders.empty() && r.orders.front().sent_ts >= kStart + 3500 && r.books_agree);
    s.feed_delay = 50, s.max_age = 60'000;
    s.faults = {{Fault::stall, kStart, 5000}, {Fault::cut, kStart + 1000, 1000}};
    r = run(s, events);
    EXPECT(!r.orders.empty() && r.orders.front().sent_ts >= kStart + 5000 && r.gaps == 0 && r.books_agree);

    // Refused after the first outage, but the refusal itself runs into a second one.
    s = plan(20, 20'000, 20);
    const i64 sent = run(s, events).orders.front().sent_ts;
    s.faults = {{Fault::cut, sent + 20, 1000}, {Fault::cut, sent + 1040, 2000}};
    r = run(s, events);
    EXPECT(r.orders[0].state == Order::unfilled && r.orders[0].known_ts == sent + 3040);

    EXPECT(!refuses([](Settings&) {}));
    EXPECT(refuses([](Settings& x) { x.order_delay = -50; }));
    EXPECT(refuses([](Settings& x) { x.feed_delay = -1; }));
    EXPECT(refuses([](Settings& x) { x.max_position = -1; }));
    EXPECT(refuses([](Settings& x) { x.faults = {{Fault::cut, 0, -1}}; }));
    EXPECT(refuses([](Settings& x) { x.max_position = 1, x.opening_position = -2; }));
}

void random_faults() {
    i64 orders = 0, partial = 0, gaps = 0, stale = 0;
#ifdef NDEBUG
    constexpr unsigned kSeeds = 300;
#else
    constexpr unsigned kSeeds = 60;  // each step costs far more with the memory checks on
#endif
    for (unsigned seed = 1; seed <= kSeeds; ++seed) {
        const auto events = wild(seed, 60'000);
        std::vector<std::pair<i64, i64>> top{{0, 0}};  // best prices after each message, from a clean replay
        Book book;
        for (const auto& e : events) {
            book.apply(e);
            top.push_back(book.valid() ? std::pair{book.bids.best().px, book.asks.best().px} : std::pair<i64, i64>{0, 0});
        }
        std::mt19937 rng(seed * 7919);
        Settings s = plan(1 + rng() % 2000, 40'000, 1 + rng() % 40);
        s.buy = rng() % 2;
        s.max_order = 1 + rng() % 300;
        s.max_position = 1 + rng() % 1500;
        s.opening_position = static_cast<i64>(rng() % 3) - 1;
        for (auto i = rng() % 9; i > 0; --i)
            s.faults.push_back({static_cast<Fault::Kind>(rng() % 4), kStart + static_cast<i64>(rng() % 45'000), static_cast<i64>(rng() % 5000)});
        const Result r = run(s, events);  // also checks position and cash against the exchange
        EXPECT(r.books_agree);
        EXPECT(r.done <= s.size && r.done == std::abs(r.position - s.opening_position));
        i64 position = s.opening_position, cash = 0, known = 0;
        for (const Order& o : r.orders) {
            const i64 sign = s.buy ? 1 : -1;
            EXPECT((std::pair{o.seen_bid, o.seen_ask}) == top[static_cast<std::size_t>(o.seq)]);
            EXPECT(o.qty > 0 && o.qty <= s.max_order && std::abs(position + sign * o.qty) <= s.max_position);
            EXPECT(o.sent_ts >= known && o.sent_ts < s.start + s.duration && o.state != Order::sent);
            EXPECT(s.buy ? o.done_notional <= o.done_qty * o.limit : o.done_notional >= o.done_qty * o.limit);
            position += sign * o.done_qty, cash -= sign * o.done_notional, known = o.known_ts;
            ++orders, partial += o.state == Order::partial;
        }
        EXPECT(position == r.position && cash == r.cash);
        gaps += r.gaps, stale += r.halted_ticks[int(Halt::stale)];
        const Result again = run(s, events);
        EXPECT(again.cash == r.cash && again.orders.size() == r.orders.size());
    }
    // The random cases are only worth something if they reach the hard paths.
    EXPECT(orders > 10 * kSeeds && partial > kSeeds && gaps > kSeeds / 2 && stale > kSeeds);
    std::printf("random: %lld orders, %lld partial, %lld gaps, %lld stale ticks\n", static_cast<long long>(orders),
                static_cast<long long>(partial), static_cast<long long>(gaps), static_cast<long long>(stale));
}

}  // namespace

int main() try {
    partial_fills_and_deadline();
    sweep_accepts_a_worse_price_only_near_the_deadline();
    limits();
    faults_one_at_a_time();
    unknown_outcome_blocks_new_orders();
    found_in_review();
    random_faults();
    std::printf(failures ? "%d checks failed\n" : "all checks passed\n", failures);
    return failures != 0;
} catch (const std::exception& e) {
    std::printf("FAILED with %s\n", e.what());
    return 1;
}
