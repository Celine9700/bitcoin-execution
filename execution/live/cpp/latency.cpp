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
