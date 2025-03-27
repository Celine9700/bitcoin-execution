// engine sample <instrument> <order units> <delays> <waits> [strict] [map]  < raw lines  > csv
// engine bench <instrument> <max lines>  < raw lines
#include "book.hpp"

#include <chrono>
#include <cstdio>
#include <cstring>
#include <iostream>
#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#endif

using namespace replay;

namespace {

template <class F>
void for_each_line(F&& f) {  // f returns false to stop
    std::vector<char> buffer(1 << 22);
    std::size_t have = 0;
    while (true) {
        if (have == buffer.size()) buffer.resize(buffer.size() * 2);
        const std::size_t got = std::fread(buffer.data() + have, 1, buffer.size() - have, stdin);
        have += got;
        std::size_t start = 0;
        while (const void* hit = std::memchr(buffer.data() + start, '\n', have - start)) {
            const std::size_t end = static_cast<const char*>(hit) - buffer.data();
            if (!f(std::string_view(buffer.data() + start, end - start))) return;
            start = end + 1;
        }
        std::memmove(buffer.data(), buffer.data() + start, have - start);
        have -= start;
        if (got == 0) break;
    }
    if (std::ferror(stdin)) throw std::runtime_error("read error");
    // OKX files end without a newline. A line cut short still fails the strict parser.
    if (have) f(std::string_view(buffer.data(), have));
}

std::vector<i64> numbers(std::string_view s) {
    std::vector<i64> out;
    while (!s.empty()) {
        const auto comma = std::min(s.find(','), s.size());
        out.push_back(parse_decimal(s.substr(0, comma), 0));
        s.remove_prefix(std::min(comma + 1, s.size()));
    }
    return out;
}

template <template <bool> class Side>
void sample(const std::string& instrument, const Config& config) {
    using ll = long long;
    auto on_signal = [](const Signal& s) {
        std::printf("S,%lld,%lld,%lld,%d,%d,%lld,%lld,%lld,%lld,%lld,%lld,%lld,%lld,%lld,%.17g\n", ll(s.t), ll(s.delay),
                    ll(s.source_ts), s.valid, s.warm, ll(s.bid), ll(s.ask), ll(s.bid_qty), ll(s.ask_qty),
                    ll(s.bid_depth), ll(s.ask_depth), ll(s.mid2), ll(s.mid2_100ms), ll(s.mid2_1s), s.vol_bp);
    };
    auto on_execution = [](const Execution& x) {
        std::printf("X,%lld,%lld,%lld,%d", ll(x.t), ll(x.wait), ll(x.source_ts), x.valid);
        for (int i = 0; i < 2; ++i)
            std::printf(",%lld,%lld,%lld,%lld", ll(x.buy[i].filled), ll(x.buy[i].notional), ll(x.sell[i].filled),
                        ll(x.sell[i].notional));
        std::printf("\n");
    };
    Sampler<Side, decltype(on_signal), decltype(on_execution)> sampler(config, on_signal, on_execution);
    LineParser parser(instrument);
    Event event;
    for_each_line([&](std::string_view line) {
        parser.parse(line, event);
        sampler.on_event(event);
        return true;
    });
    const auto& q = sampler.quality();
    if (q.messages == 0) throw std::runtime_error("no messages");
    std::printf("Q,%lld,%lld,%lld,%lld,%lld,%lld\n", ll(q.messages), ll(q.snapshots), ll(q.first_ts), ll(q.last_ts),
                ll(q.max_gap), ll(q.invalid_books));
}

using Clock = std::chrono::steady_clock;
double ns(Clock::duration d) { return std::chrono::duration<double, std::nano>(d).count(); }

// Times batches, because one update is close to the clock's own resolution.
template <class F>
void timed(const char* name, std::size_t n, F&& run) {
    constexpr std::size_t kBatch = 100;
    constexpr int kRepeats = 5;
    std::vector<double> batches, totals;
    for (int r = -1; r < kRepeats; ++r) {  // pass -1 warms caches and is discarded
        double total = 0;
        for (std::size_t i = 0; i + kBatch <= n; i += kBatch) {
            const auto begin = Clock::now();
            for (std::size_t j = i; j < i + kBatch; ++j) run(j);
            const double t = ns(Clock::now() - begin);
            total += t;
            if (r >= 0) batches.push_back(t / kBatch);
        }
        if (r >= 0) totals.push_back(total / static_cast<double>(n / kBatch * kBatch));
    }
    std::ranges::sort(batches);
    std::ranges::sort(totals);
    std::printf("%-22s mean/message %8.1f ns (runs %.1f to %.1f)  batch p50 %8.1f  p99 %8.1f\n", name,
                totals[kRepeats / 2], totals.front(), totals.back(), batches[batches.size() / 2],
                batches[batches.size() * 99 / 100]);
}

void bench(const std::string& instrument, std::size_t limit) {
    std::vector<std::string> lines;
    for_each_line([&](std::string_view line) {
        lines.emplace_back(line);
        return lines.size() < limit;
    });
    if (lines.size() < 1000) throw std::runtime_error("need at least 1000 lines");
    std::vector<Event> events(lines.size());
    LineParser parser(instrument);
    std::size_t bytes = 0, changes = 0;
    for (std::size_t i = 0; i < lines.size(); ++i) {
        parser.parse(lines[i], events[i]);
        bytes += lines[i].size();
        changes += events[i].asks.size() + events[i].bids.size();
    }
    std::printf("messages %zu  MB %.1f  level changes per message %.1f\n", lines.size(),
                static_cast<double>(bytes) / 1e6, static_cast<double>(changes) / static_cast<double>(lines.size()));
    Event scratch;
    timed("parse", lines.size(), [&](std::size_t i) { parser.parse(lines[i], scratch); });
    Book<FlatSide> flat;
    timed("book update, flat", events.size(), [&](std::size_t i) { flat.apply(events[i]); });
    Book<MapSide> map;
    timed("book update, std::map", events.size(), [&](std::size_t i) { map.apply(events[i]); });
    if (flat.mid2() != map.mid2()) throw std::runtime_error("the two books disagree");
}

}  // namespace

int main(int argc, char** argv) try {
#ifdef _WIN32
    _setmode(_fileno(stdin), _O_BINARY);
    _setmode(_fileno(stdout), _O_BINARY);
#endif
    const std::vector<std::string> args(argv + 1, argv + argc);
    if (args.size() == 3 && args[0] == "bench") {
        bench(args[1], static_cast<std::size_t>(parse_decimal(args[2], 0)));
    } else if (args.size() >= 5 && args[0] == "sample") {
        Config config;
        config.order = parse_decimal(args[2], 0);
        config.delays = numbers(args[3]);
        config.waits = numbers(args[4]);
        bool map = false;
        for (std::size_t i = 5; i < args.size(); ++i) {
            if (args[i] == "strict") config.strict = true;
            else if (args[i] == "map") map = true;
            else throw std::runtime_error("unknown option " + args[i]);
        }
        if (map) sample<MapSide>(args[1], config);
        else sample<FlatSide>(args[1], config);
    } else {
        throw std::runtime_error("usage: engine sample|bench ...");
    }
    if (std::fflush(stdout) != 0) throw std::runtime_error("write error");
} catch (const std::exception& e) {
    std::cerr << "engine: " << e.what() << '\n';
    return 1;
}
