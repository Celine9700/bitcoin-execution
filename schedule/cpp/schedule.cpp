// schedule <instrument> <signals file> <scenario>...   < raw order book lines   > one csv row per simulated order
// scenario   name:size units:order delay ms:position limit units
// signals    "<slot ms> <buy waits 0|1> <sell waits 0|1>" per line. A slot without a line does not wait.
// The order book reader is release 1's, unchanged.
#include "../../execution/cpp/book.hpp"

#include <cstdio>
#include <fstream>
#include <iostream>
#include <sstream>
#include <unordered_map>
#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#endif

using namespace replay;

namespace {

constexpr i64 kSlot = 5000, kSlots = 60, kSlices = 30, kFeedDelay = 50, kMaxAge = 1000;
constexpr i64 kLimitBp = 1, kLastLimitBp = 10, kDay = 86'400'000;
constexpr i64 kFirst = 300'000, kLast = kDay - 600'000;  // the first and last start within a day

struct Scenario {
    std::string name;
    i64 size, delay, limit;
};

enum Policy { immediate, equal_slices, signal };
constexpr std::array kPolicies{"immediate", "equal_slices", "signal"};

struct Order {
    std::size_t scenario;
    Policy policy;
    bool buy;
    i64 start = 0, mid2 = 0, filled = 0, notional = 0;
    i64 pending = 0, limit = 0;  // the child order on its way
    i64 children = 0, partial = 0, halted = 0, limited = 0, last_fill = 0;
    std::map<i64, i64> taken{};  // size this order used at each price
};

struct Seen {
    bool ok;
    i64 bid, ask;
};

class Simulator {
public:
    Simulator(std::vector<Scenario> s, std::unordered_map<i64, std::array<bool, 2>> waits) : scenarios_(std::move(s)), waits_(std::move(waits)) {
        times_.push_back({-kFeedDelay, true});
        for (const auto& x : scenarios_)
            if (std::ranges::find(times_, std::pair{x.delay, false}) == times_.end()) times_.push_back({x.delay, false});
        std::ranges::sort(times_);
        for (std::size_t i = 0; i < scenarios_.size(); ++i)
            for (const Policy p : {immediate, equal_slices, signal})
                for (const bool buy : {true, false}) orders_.push_back({i, p, buy});
    }

    void on_event(const Event& e) {
        if (!started_) {
            if (!e.snapshot) throw std::runtime_error("stream must start with a snapshot");
            started_ = true;
            slot_ = (e.ts + kFeedDelay + kSlot - 1) / kSlot * kSlot;
        } else {
            if (e.ts < ts_) throw std::runtime_error("time went backwards");
            // Only a later message proves that the book at a moment is complete.
            for (; slot_ + times_[next_].first < e.ts; ++next_ == times_.size() ? (next_ = 0, slot_ += kSlot) : 0) {
                if (times_[next_].second) decide();
                else arrive(times_[next_].first);
            }
        }
        book_.apply(e);
        ts_ = e.ts;
        for (Order& o : orders_) {
            if (o.taken.empty()) continue;
            if (e.snapshot) o.taken.clear();
            else for (const auto& x : o.buy ? e.asks : e.bids) o.taken.erase(x.px);
        }
    }

private:
    void decide() {
        const i64 since = (slot_ % kDay) % (kSlot * kSlots), n = since / kSlot, start = slot_ - since;
        const Seen seen{book_.valid() && slot_ - kFeedDelay - ts_ <= kMaxAge, book_.valid() ? book_.bids.best().px : 0,
                        book_.valid() ? book_.asks.best().px : 0};
        const auto w = waits_.find(slot_);
        for (Order& o : orders_) {
            const Scenario& s = scenarios_[o.scenario];
            if (n == 0) {
                o = Order{o.scenario, o.policy, o.buy};
                // An order needs a price to be measured against.
                if (seen.ok && start % kDay >= kFirst && start % kDay <= kLast) o.start = start, o.mid2 = seen.bid + seen.ask;
            }
            if (o.start == 0) continue;
            i64 slices = kSlices;
            if (o.policy != immediate) {
                slices = n / 2 + 1;
                const bool fresh = n % 2 == 0;  // a new slice is due in this slot
                if (o.policy == signal && fresh && w != waits_.end() && w->second[o.buy ? 0 : 1]) --slices;
            }
            const i64 due = slices == kSlices ? s.size : s.size / kSlices * slices;
            i64 want = due - o.filled;
            if (want <= 0) continue;
            if (!seen.ok) {
                ++o.halted;
                continue;
            }
            if (want > s.limit - o.filled) want = s.limit - o.filled, ++o.limited;
            if (want <= 0) continue;
            const i64 touch = o.buy ? seen.ask : seen.bid, room = touch * (n == kSlots - 1 ? kLastLimitBp : kLimitBp) / 10'000;
            o.pending = want, o.limit = o.buy ? touch + room : touch - room;
            ++o.children;
        }
    }

    void arrive(i64 delay) {
        const bool last = (slot_ % kDay) / kSlot % kSlots == kSlots - 1;
        for (Order& o : orders_) {
            if (scenarios_[o.scenario].delay != delay || o.start == 0) continue;
            if (o.pending > 0) {
                const i64 got = !book_.valid() ? 0 : o.buy ? take(book_.asks, o) : take(book_.bids, o);
                o.partial += got > 0 && got < o.pending;
                if (got > 0) o.last_fill = slot_ + delay - o.start;
                o.filled += got;
                o.pending = 0;
            }
            if (last) {
                std::printf("%s,%s,%s,%lld,%lld,%lld,%lld,%lld,%lld,%lld,%lld,%lld,%lld\n", scenarios_[o.scenario].name.c_str(), kPolicies[o.policy],
                            o.buy ? "buy" : "sell", ll(o.start), ll(scenarios_[o.scenario].size), ll(o.mid2), ll(o.filled), ll(o.notional),
                            ll(o.children), ll(o.partial), ll(o.halted), ll(o.limited), ll(o.last_fill));
                o.start = 0;
            }
        }
    }

    template <class Side>
    static i64 take(const Side& side, Order& o) {
        i64 got = 0;
        side.visit([&](const Level& x) {
            if (o.buy ? x.px > o.limit : x.px < o.limit) return false;
            i64& used = o.taken[x.px];
            const i64 n = std::min(std::max<i64>(x.qty - used, 0), o.pending - got);
            used += n, got += n, o.notional += n * x.px;
            return got < o.pending;
        });
        return got;
    }

    using ll = long long;
    std::vector<Scenario> scenarios_;
    std::unordered_map<i64, std::array<bool, 2>> waits_;
    std::vector<std::pair<i64, bool>> times_;  // offset from the slot, and whether it is the decision
    std::vector<Order> orders_;
    Book<FlatSide> book_;
    std::size_t next_ = 0;
    i64 slot_ = 0, ts_ = 0;
    bool started_ = false;
};

}  // namespace

int main(int argc, char** argv) try {
#ifdef _WIN32
    _setmode(_fileno(stdin), _O_BINARY);
#endif
    if (argc < 4) throw std::runtime_error("usage: schedule <instrument> <signals file> <name:size:delay:limit>...");
    std::vector<Scenario> scenarios;
    for (int i = 3; i < argc; ++i) {
        std::istringstream in(argv[i]);
        std::string name, part;
        std::vector<i64> numbers;
        std::getline(in, name, ':');
        while (std::getline(in, part, ':')) numbers.push_back(parse_decimal(part, 0));
        if (numbers.size() != 3 || numbers[0] < kSlices || numbers[1] >= kSlot - kFeedDelay) throw std::runtime_error("bad scenario " + std::string(argv[i]));
        scenarios.push_back({name, numbers[0], numbers[1], numbers[2]});
    }
    std::ifstream file(argv[2]);
    if (!file) throw std::runtime_error("cannot read the signals");
    std::unordered_map<i64, std::array<bool, 2>> waits;
    for (i64 t, a, b; file >> t >> a >> b;) waits[t] = {a != 0, b != 0};
    if (!file.eof()) throw std::runtime_error("bad signals line");
    std::printf("scenario,policy,side,start,size,mid2,filled,notional,children,partial,halted,limited,last_fill_ms\n");
    Simulator simulator(std::move(scenarios), std::move(waits));
    LineParser parser(argv[1]);
    Event event;
    std::string line;
    std::ios::sync_with_stdio(false);
    while (std::getline(std::cin, line)) {
        parser.parse(line, event);
        simulator.on_event(event);
    }
    if (std::cin.bad() || std::fflush(stdout) != 0) throw std::runtime_error("read or write error");
} catch (const std::exception& e) {
    std::cerr << "schedule: " << e.what() << '\n';
    return 1;
}
