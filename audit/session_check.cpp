// Offline black-box checks for the simulated client. No files or external feeds.
#include "../execution/live/cpp/session.hpp"
#include <iostream>

using namespace live;

static Settings plan() {
    Settings s;
    s.start = 120;
    s.duration = 1000;
    s.slices = s.size = 1;
    s.feed_delay = s.order_delay = s.report_delay = 10;
    s.sweep = 0;
    return s;
}

static Result play(const Settings& s) {
    Session session(s);
    session.on_event({0, true, {{101, 10}}, {{99, 10}}});
    // Ordinary updates, no new snapshots or changes at the best prices.
    for (i64 t = 100; t <= 2000; t += 100)
        session.on_event({t, false, {{102, t}}, {}});
    const auto r = session.finish();
    std::cout << " done=" << r.done << " limited=" << r.limited_ticks << " retries=" << r.resubscribes;
    if (!r.orders.empty())
        std::cout << " first_sent=" << r.orders.front().sent_ts << " first_known=" << r.orders.front().known_ts;
    return r;
}

int main() {
    int total = 0, failures = 0;
    auto check = [&](const char* name, auto test) {
        ++total;
        std::cout << name;
        try {
            if (test()) {
                std::cout << " PASS\n";
                return;
            }
        } catch (const std::exception& e) {
            std::cout << " " << e.what();
        }
        std::cout << " FAIL\n";
        ++failures;
    };
    check("known cash and timestamps", [] {
        const auto r = play(plan());
        return r.done == 1 && r.cash == -101 && r.orders.size() == 1 &&
               r.orders.front().sent_ts == 120 && r.orders.front().known_ts == 140;
    });
    check("cross zero up to a finite cap", [] {
        auto s = plan();
        s.size = 3;
        s.opening_position = -1;
        s.max_position = 1;
        const auto r = play(s);
        return r.done == 2 && r.position == 1 && r.cash == -202;
    });
    for (bool buy : {true, false}) {
        check(buy ? "cover a short with default cap" : "sell a long with default cap", [buy] {
            auto s = plan();
            s.buy = buy;
            s.opening_position = buy ? -1 : 1;
            const auto r = play(s);
            return r.done == 1 && r.position == 0 && r.cash == (buy ? -101 : 99);
        });
    }
    check("lost initial snapshot triggers recovery", [] {
        auto s = plan();
        s.faults = {{Fault::drop, 0, 0}};
        const auto r = play(s);
        return r.resubscribes > 0 && r.books_agree && r.done == 1;
    });
    check("in-flight snapshot cannot reactivate a disconnected client", [] {
        auto s = plan();
        s.feed_delay = 100;  // snapshot sent at 0, cut at 50, delivery scheduled at 100
        s.faults = {{Fault::cut, 50, 400}};
        const auto r = play(s);
        return r.done == 1 && !r.orders.empty() && r.orders.front().sent_ts >= 450;
    });
    check("rejected order report waits through a second cut", [] {
        auto s = plan();
        s.faults = {{Fault::cut, 125, 50}, {Fault::cut, 180, 120}};
        const auto r = play(s);
        // Sent at 120, reaches the broken line at 130. Refusal at 175+10 is offline again.
        return !r.orders.empty() && r.orders.front().state == Order::unfilled &&
               r.orders.front().known_ts >= 300;
    });
    check("reject negative order latency", [] {
        auto s = plan();
        s.order_delay = -50;
        try { (void)Session(s); } catch (const std::exception&) { return true; }
        (void)play(s);  // Show the reported timestamps when the setting is accepted.
        return false;
    });
    std::cout << total - failures << " passed, " << failures << " failed\n";
    return failures != 0;
}
