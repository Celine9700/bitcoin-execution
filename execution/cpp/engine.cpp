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
