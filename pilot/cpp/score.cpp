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
