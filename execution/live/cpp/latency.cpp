// latency each <instrument> <max lines>  < raw lines   time of every single message, by stage
// latency memory <instrument>            < raw lines   peak memory of a full streaming replay
#include "../../cpp/book.hpp"

#include <chrono>
#include <cstdio>
#include <iostream>
#include <x86intrin.h>
#ifdef _WIN32
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <psapi.h>
#include <fcntl.h>
#include <io.h>
#else
#include <sys/resource.h>
#endif

using namespace replay;

namespace {

// The processor's cycle counter resolves about 20 ns. The Windows clock only resolves 100 ns.
std::uint64_t ticks() {
    unsigned cpu;
    const auto t = __rdtscp(&cpu);
    _mm_lfence();
    return t;
}

double ns_per_tick() {
    using Clock = std::chrono::steady_clock;
    const auto begin = Clock::now();
    const auto first = ticks();
    while (Clock::now() - begin < std::chrono::milliseconds(300)) {}
    const auto last = ticks();
    return std::chrono::duration<double, std::nano>(Clock::now() - begin).count() / static_cast<double>(last - first);
}

double peak_mb() {
#ifdef _WIN32
    PROCESS_MEMORY_COUNTERS c{};
    GetProcessMemoryInfo(GetCurrentProcess(), &c, sizeof c);
    return static_cast<double>(c.PeakWorkingSetSize) / 1048576;
#else
    rusage u{};
    getrusage(RUSAGE_SELF, &u);
    return static_cast<double>(u.ru_maxrss) / 1024;
#endif
}

// What a decision needs from the book: both best prices, depth on each side, and the price of one order.
i64 decide(const Book<FlatSide>& book, i64 order) {
    if (!book.valid()) return 0;
    return book.mid2() + depth(book.bids) - depth(book.asks) + walk(book.asks, order).notional - walk(book.bids, order).notional;
}

void each(const std::string& instrument, std::size_t limit) {
    std::vector<std::string> lines;
    for (std::string line; lines.size() < limit && std::getline(std::cin, line);) lines.push_back(line);
    if (lines.size() < 1000) throw std::runtime_error("need at least 1000 lines");
    constexpr std::size_t kStages = 4, kRuns = 5;
    const char* names[kStages] = {"parse", "book update", "decide", "whole message"};
    const double unit = ns_per_tick();
    std::vector<std::uint32_t> times[kStages];
    for (auto& t : times) t.resize(lines.size());
    std::vector<std::array<double, 5>> rows[kStages];
    std::vector<double> rates;
    i64 sink = 0;
    for (std::size_t run = 0; run <= kRuns; ++run) {  // run 0 warms up and is discarded
        LineParser parser(instrument);
        Book<FlatSide> book;
        Event event;
        const auto start = ticks();
        for (std::size_t i = 0; i < lines.size(); ++i) {
            const auto a = ticks();
            parser.parse(lines[i], event);
            const auto b = ticks();
            book.apply(event);
            const auto c = ticks();
            sink += decide(book, 1'000'000);
            const auto d = ticks();
            times[0][i] = static_cast<std::uint32_t>(b - a);
            times[1][i] = static_cast<std::uint32_t>(c - b);
            times[2][i] = static_cast<std::uint32_t>(d - c);
            times[3][i] = static_cast<std::uint32_t>(d - a);
        }
        const double seconds = static_cast<double>(ticks() - start) * unit / 1e9;
        if (run == 0) continue;
        rates.push_back(static_cast<double>(lines.size()) / seconds);
        for (std::size_t s = 0; s < kStages; ++s) {
            std::ranges::sort(times[s]);
            const auto at = [&](double q) { return times[s][static_cast<std::size_t>(q * static_cast<double>(lines.size() - 1))] * unit; };
            rows[s].push_back({at(.5), at(.95), at(.99), at(.999), at(1)});
        }
    }
    std::uint64_t overhead = ~0ull;
    for (int i = 0; i < 1000; ++i) {
        const auto a = ticks();
        overhead = std::min(overhead, ticks() - a);
    }
    const auto middle = [](std::vector<double> v) { return std::ranges::sort(v), v[v.size() / 2]; };
    std::printf("{\"messages\": %zu, \"runs\": %zu, \"timer_ns\": %.0f, \"messages_per_second\": %.0f, \"checksum\": %lld,\n \"ns\": {",
                lines.size(), kRuns, static_cast<double>(overhead) * unit, middle(rates), static_cast<long long>(sink));
    const char* quantiles[] = {"p50", "p95", "p99", "p99.9", "max"};
    for (std::size_t s = 0; s < kStages; ++s) {
        std::printf("%s\n  \"%s\": {", s ? "," : "", names[s]);
        for (std::size_t q = 0; q < 5; ++q) {
            std::vector<double> v;
            for (const auto& r : rows[s]) v.push_back(r[q]);
            std::ranges::sort(v);
            std::printf("%s\"%s\": [%.0f, %.0f, %.0f]", q ? ", " : "", quantiles[q], v[0], v[kRuns / 2], v[kRuns - 1]);
        }
        std::printf("}");
    }
    std::printf("}}\n");
}

void memory(const std::string& instrument) {
    const double before = peak_mb();
    const auto begin = std::chrono::steady_clock::now();
    i64 rows = 0;
    auto count = [&](const auto&) { ++rows; };
    Config config;
    config.order = 1'000'000;
    config.delays = {0, 50, 100, 250, 500};
    config.waits = {50, 1050};
    Sampler<FlatSide, decltype(count), decltype(count)> sampler(config, count, count);
    LineParser parser(instrument);
    Event event;
    for (std::string line; std::getline(std::cin, line);) {
        parser.parse(line, event);
        sampler.on_event(event);
    }
    std::printf("{\"messages\": %lld, \"sample_rows\": %lld, \"seconds\": %.2f, \"peak_mb\": %.1f, \"peak_mb_at_start\": %.1f}\n",
                static_cast<long long>(sampler.quality().messages), static_cast<long long>(rows),
                std::chrono::duration<double>(std::chrono::steady_clock::now() - begin).count(), peak_mb(), before);
}

}  // namespace

int main(int argc, char** argv) try {
#ifdef _WIN32
    _setmode(_fileno(stdin), _O_BINARY);
#endif
    std::ios::sync_with_stdio(false);
    const std::vector<std::string> args(argv + 1, argv + argc);
    if (args.size() == 3 && args[0] == "each") each(args[1], static_cast<std::size_t>(parse_decimal(args[2], 0)));
    else if (args.size() == 2 && args[0] == "memory") memory(args[1]);
    else throw std::runtime_error("usage: latency each <instrument> <max lines> | latency memory <instrument>");
} catch (const std::exception& e) {
    std::cerr << "latency: " << e.what() << '\n';
    return 1;
}
