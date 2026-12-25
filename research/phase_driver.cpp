// Replay one stream and share the book across four decision grids. The sampler
// uses a common base time T. At phase p the observation is T+p-50 and the two
// executions are T+p+50 and T+p+1050. Python restores the decision clock T+p.
#include "../execution/cpp/book.hpp"

#include <iomanip>
#include <iostream>
#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#endif

using namespace replay;

template<class... Values>
void row(char kind, Values... fields) {
    std::cout << kind;
    ((std::cout << ',' << fields), ...);
    std::cout << '\n';
}

int main(int argc, char** argv) try {
    if (argc < 7) throw std::runtime_error("expected instrument order delay wait1 wait2 phase...");
#ifdef _WIN32
    _setmode(_fileno(stdin), _O_BINARY);
#endif
    std::ios::sync_with_stdio(false);
    std::cin.tie(nullptr);
    std::cout << std::setprecision(17);
    Config config;
    config.order = parse_decimal(argv[2], 0);
    for (int i = 6; i < argc; ++i) {
        const i64 phase = parse_decimal(argv[i], 0);
        config.delays.push_back(parse_decimal(argv[3], 0) - phase);
        for (int j : {4, 5}) config.waits.push_back(parse_decimal(argv[j], 0) + phase);
    }
    auto signal = [](const Signal& s) {
        row('S', s.t, s.delay, s.source_ts, s.valid, s.warm, s.bid, s.ask, s.bid_qty, s.ask_qty,
            s.bid_depth, s.ask_depth, s.mid2, s.mid2_100ms, s.mid2_1s, s.vol_bp);
    };
    auto fill = [](const Execution& x) {
        row('X', x.t, x.wait, x.source_ts, x.valid, x.buy[0].filled, x.buy[0].notional,
            x.sell[0].filled, x.sell[0].notional, x.buy[1].filled, x.buy[1].notional,
            x.sell[1].filled, x.sell[1].notional);
    };
    Sampler<FlatSide, decltype(signal), decltype(fill)> sampler(config, signal, fill);
    LineParser parser(argv[1]);
    std::string line;
    Event event;
    while (std::getline(std::cin, line)) {
        parser.parse(line, event);
        sampler.on_event(event);
    }
    if (std::cin.bad() || !std::cin.eof()) throw std::runtime_error("input failure");
    const auto& q = sampler.quality();
    if (!q.messages) throw std::runtime_error("empty stream");
    row('Q', q.messages, q.snapshots, q.first_ts, q.last_ts, q.max_gap, q.invalid_books);
    if (!std::cout.flush()) throw std::runtime_error("output failure");
} catch (const std::exception& e) {
    std::cerr << e.what() << '\n';
    return 1;
}
