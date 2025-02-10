// Independent sampler for the fixed 1 s horizon / 2 s grid in replay.py.
#include <algorithm>
#include <array>
#include <cstdint>
#include <deque>
#include <iomanip>
#include <iostream>
#include <iterator>

struct Quote {
    std::int64_t ts;
    int bid, ask;
    double bid_size, ask_size;
};

struct Result {
    double mid{}, crossed{};
    int correct{}, flat{}, wrong{};

    void add(int sign, const Quote& a, const Quote& b) {
        const int move = sign * (b.ask + b.bid - a.ask - a.bid);
        const int cross = sign > 0 ? b.bid - a.ask : a.bid - b.ask;
        const double scale = 10000.0 / (a.ask + a.bid);
        mid += move * scale;
        crossed += 2 * cross * scale;
        correct += move > 0;
        flat += move == 0;
        wrong += move < 0;
    }
};

int main() {
    std::ios::sync_with_stdio(false);
    std::cin.tie(nullptr);
    constexpr std::array delays{0, 50, 100, 250, 500, 1000};
    constexpr int stride = 2000, horizon = 1000, max_age = 1000;
    std::array<Result, delays.size()> results{};
    std::deque<Quote> history;
    std::int64_t start = 0;
    int messages = 0, windows = 0, stale = 0, ties = 0, buys = 0, sells = 0;

    // Keep the last observation before each window plus its in-window updates.
    // upper_bound selects the final update at a cutoff, including repeated times.
    auto as_of = [&](std::int64_t cutoff) -> const Quote& {
        return *std::prev(std::ranges::upper_bound(history, cutoff, {}, &Quote::ts));
    };
    Quote q;
    while (std::cin >> q.ts >> q.bid >> q.ask >> q.bid_size >> q.ask_size) {
        if (history.empty()) start = (q.ts + stride - 1) / stride * stride;
        else if (q.ts < history.back().ts) return 1;
        ++messages;
        // Require a later message, even if the stream ends exactly on a cutoff.
        while (q.ts > start + stride) {
            ++windows;
            const auto& signal = as_of(start);
            const bool expired = std::ranges::any_of(delays, [&](int d) {
                const auto t = start + d;
                return t - as_of(t).ts > max_age ||
                       t + horizon - as_of(t + horizon).ts > max_age;
            });
            if (expired) ++stale;
            else if (signal.bid_size == signal.ask_size) ++ties;
            else {
                const int sign = signal.bid_size > signal.ask_size ? 1 : -1;
                if (sign > 0) ++buys;
                else ++sells;
                for (std::size_t i = 0; i < delays.size(); ++i) {
                    const auto t = start + delays[i];
                    results[i].add(sign, as_of(t), as_of(t + horizon));
                }
            }
            start += stride;
            while (history.size() > 1 && history[1].ts <= start) history.pop_front();
        }
        history.push_back(q);
    }
    const int n = buys + sells;
    if (!std::cin.eof() || !n) return 1;
    std::cout << messages << ' ' << windows << ' ' << stale << ' ' << ties << ' '
              << buys << ' ' << sells << '\n' << std::setprecision(17);
    for (std::size_t i = 0; i < delays.size(); ++i) {
        const auto& r = results[i];
        std::cout << delays[i] << ' ' << n << ' ' << r.correct << ' ' << r.flat
                  << ' ' << r.wrong << ' ' << r.mid/n << ' ' << r.crossed/n
                  << ' ' << r.crossed/n - 2 << '\n';
    }
}
