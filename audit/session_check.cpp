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
