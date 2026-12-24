// Exact-integer order book replay for OKX 400-level depth files.
#pragma once
#include <algorithm>
#include <array>
#include <charconv>
#include <cmath>
#include <cstdint>
#include <deque>
#include <functional>
#include <limits>
#include <map>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>

namespace replay {

using i64 = std::int64_t;

constexpr int kPriceDigits = 1;  // price tick 0.1
constexpr int kSizeDigits = 8;   // size unit 1e-8 of a coin (spot) or of a contract (swap)
constexpr std::size_t kDepth = 5;

struct Level {
    i64 px;
    i64 qty;
    bool operator==(const Level&) const = default;
};

struct Event {
    i64 ts{};
    bool snapshot{};
    std::vector<Level> asks, bids;
};

// "0.0012", "1.138e-05" and "86526" become exact integers. Anything that does
// not fit the declared number of digits is an error, never rounded.
inline i64 parse_decimal(std::string_view s, int digits) {
    i64 value = 0;
    int exponent = digits;
    std::size_t i = 0;
    bool any = false, point = false;
    for (; i < s.size() && s[i] != 'e' && s[i] != 'E'; ++i) {
        if (s[i] == '.' && !point) {
            point = true;
            continue;
        }
        if (s[i] < '0' || s[i] > '9') throw std::runtime_error("bad number");
        if (value > (std::numeric_limits<i64>::max() - 9) / 10) throw std::runtime_error("number overflow");
        value = value * 10 + (s[i] - '0');
        exponent -= point;
        any = true;
    }
    if (!any) throw std::runtime_error("empty number");
    if (i < s.size()) {
        int e = 0;
        const char* first = s.data() + i + 1;
        const char* last = s.data() + s.size();
        if (first < last && *first == '+') ++first;
        const auto [end, error] = std::from_chars(first, last, e);
        if (error != std::errc{} || end != last || e < -100 || e > 100) throw std::runtime_error("bad exponent");
        exponent += e;
    }
    if (value == 0) return 0;
    for (; exponent > 0; --exponent) {
        if (value > std::numeric_limits<i64>::max() / 10) throw std::runtime_error("number overflow");
        value *= 10;
    }
    for (; exponent < 0; ++exponent) {
        if (value % 10) throw std::runtime_error("number finer than its unit");
        value /= 10;
    }
    return value;
}

// Strict reader for the one line layout these files use. A changed layout must
// stop the run, so there is no general JSON fallback.
class LineParser {
public:
    explicit LineParser(std::string instrument) : instrument_(std::move(instrument)) {}

    void parse(std::string_view line, Event& out) {
        s_ = line;
        expect("{\"instId\":\"");
        if (quoted() != instrument_) throw std::runtime_error("unexpected instrument");
        expect(",\"action\":\"");
        const auto action = quoted();
        if (action != "snapshot" && action != "update") throw std::runtime_error("unexpected action");
        out.snapshot = action == "snapshot";
        expect(",\"ts\":\"");
        out.ts = parse_decimal(quoted(), 0);
        expect(",\"asks\":[");
        levels(out.asks);
        expect(",\"bids\":[");
        levels(out.bids);
        expect("}");
        if (!s_.empty()) throw std::runtime_error("trailing text");
    }

private:
    void expect(std::string_view text) {
        if (!s_.starts_with(text)) throw std::runtime_error("unexpected layout, wanted " + std::string(text));
        s_.remove_prefix(text.size());
    }
    std::string_view quoted() {  // reads up to and including the closing quote
        const auto end = s_.find('"');
        if (end == std::string_view::npos) throw std::runtime_error("unterminated string");
        const auto value = s_.substr(0, end);
        s_.remove_prefix(end + 1);
        return value;
    }
    void levels(std::vector<Level>& out) {
        out.clear();
        if (s_.starts_with("]")) return s_.remove_prefix(1);
        while (true) {
            expect("[\"");
            Level level{};
            level.px = parse_decimal(quoted(), kPriceDigits);
            expect(",\"");
            level.qty = parse_decimal(quoted(), kSizeDigits);
            expect(",\"");
            quoted();  // order count, unused
            expect("]");
            if (level.px <= 0) throw std::runtime_error("price must be positive");
            out.push_back(level);
            if (s_.starts_with("]")) return s_.remove_prefix(1);
            expect(",");
        }
    }
    std::string instrument_;
    std::string_view s_;
};

// Contiguous levels with the best price at the back. Most changes happen near
// the best price, so few elements move.
template <bool IsBid>
class FlatSide {
public:
    void clear() { v_.clear(); }
    bool empty() const { return v_.empty(); }
    const Level& best() const { return v_.back(); }
    void set(const Level& x) {
        const auto it = std::ranges::lower_bound(v_, x.px, worse, &Level::px);
        const bool found = it != v_.end() && it->px == x.px;
        if (x.qty == 0) {
            if (found) v_.erase(it);
        } else if (found) {
            it->qty = x.qty;
        } else {
            v_.insert(it, x);
        }
    }
    template <class F>
    void visit(F&& f) const {  // best first, stops when f returns false
        for (auto it = v_.rbegin(); it != v_.rend() && f(*it); ++it) {}
    }

private:
    static constexpr auto worse = [](i64 a, i64 b) { return IsBid ? a < b : a > b; };
    std::vector<Level> v_;
};

// Textbook ordered map, kept as the reference the flat version is checked against.
template <bool IsBid>
class MapSide {
public:
    void clear() { m_.clear(); }
    bool empty() const { return m_.empty(); }
    Level best() const { return {m_.begin()->first, m_.begin()->second}; }
    void set(const Level& x) {
        if (x.qty == 0) m_.erase(x.px);
        else m_[x.px] = x.qty;
    }
    template <class F>
    void visit(F&& f) const {
        for (const auto& [px, qty] : m_)
            if (!f(Level{px, qty})) break;
    }

private:
    std::map<i64, i64, std::conditional_t<IsBid, std::greater<>, std::less<>>> m_;
};

struct Fill {
    i64 filled{};
    i64 notional{};  // price ticks times size units
};

template <template <bool> class Side>
struct Book {
    Side<true> bids;
    Side<false> asks;

    void apply(const Event& e) {
        if (e.snapshot) {
            bids.clear();
            asks.clear();
        }
        for (const auto& x : e.bids) bids.set(x);
        for (const auto& x : e.asks) asks.set(x);
    }
    bool valid() const { return !bids.empty() && !asks.empty() && bids.best().px < asks.best().px; }
    i64 mid2() const { return bids.best().px + asks.best().px; }  // twice the midpoint, exact
};

// Take displayed liquidity, best price first. A shortfall stays visible in `filled`.
template <class Side>
Fill walk(const Side& side, i64 qty) {
    Fill out;
    side.visit([&](const Level& x) {
        const i64 take = std::min(x.qty, qty - out.filled);
        out.filled += take;
        out.notional += take * x.px;
        return out.filled < qty;
    });
    return out;
}

template <class Side>
i64 depth(const Side& side) {
    i64 total = 0;
    std::size_t n = 0;
    side.visit([&](const Level& x) {
        total += x.qty;
        return ++n < kDepth;
    });
    return total;
}

struct Signal {  // what a trader could see at `cutoff`
    i64 t, delay, source_ts;
    bool valid, warm;
    i64 bid, ask, bid_qty, ask_qty, bid_depth, ask_depth, mid2, mid2_100ms, mid2_1s;
    double vol_bp;
};

struct Execution {  // what an order arriving at t + wait would get
    i64 t, wait, source_ts;
    bool valid;
    std::array<Fill, 2> buy, sell;  // full size, half size
};

struct Quality {
    i64 messages{}, snapshots{}, first_ts{}, last_ts{}, max_gap{}, invalid_books{};
};

struct Config {
    i64 stride = 5000;
    i64 order = 0;  // size units, 0 disables executions
    std::vector<i64> delays, waits;
    bool strict = false;  // true: an event stamped exactly at the cutoff is not yet visible
};

template <template <bool> class Side, class OnSignal, class OnExecution>
class Sampler {
public:
    Sampler(Config c, OnSignal s, OnExecution x) : config_(std::move(c)), on_signal_(s), on_execution_(x) {
        for (const i64 d : config_.delays) points_.push_back({-d, true, d});
        if (config_.order > 0)
            for (const i64 w : config_.waits) points_.push_back({w, false, w});
        if (points_.empty()) throw std::runtime_error("nothing to sample");
        std::ranges::stable_sort(points_, {}, &Point::offset);
        if (points_.back().offset - points_.front().offset >= config_.stride)
            throw std::runtime_error("sample windows overlap");
    }

    void on_event(const Event& e) {
        if (quality_.messages == 0) {
            if (!e.snapshot) throw std::runtime_error("stream must start with a snapshot");
            quality_.first_ts = e.ts;
            const i64 earliest = e.ts - points_.front().offset;
            grid_ = (earliest + config_.stride - 1) / config_.stride * config_.stride;
        } else {
            if (e.ts < quality_.last_ts) throw std::runtime_error("time went backwards");
            // Only a later message proves that a cutoff is complete.
            for (i64 cut; cut = grid_ + points_[next_].offset, config_.strict ? cut <= e.ts : cut < e.ts;) {
                sample(points_[next_], cut);
                if (++next_ == points_.size()) {
                    next_ = 0;
                    grid_ += config_.stride;
                }
            }
            quality_.max_gap = std::max(quality_.max_gap, e.ts - quality_.last_ts);
        }
        book_.apply(e);
        quality_.last_ts = e.ts;
        ++quality_.messages;
        quality_.snapshots += e.snapshot;
        if (!book_.valid()) {
            ++quality_.invalid_books;
        } else if (const i64 m = book_.mid2(); mids_.empty() || mids_.back().mid2 != m) {
            mids_.push_back({e.ts, m});
        }
        const i64 oldest = grid_ + points_.front().offset - kVolWindow - 1;
        while (mids_.size() > 1 && mids_[1].ts <= oldest) mids_.pop_front();
    }

    const Quality& quality() const { return quality_; }
    const Book<Side>& book() const { return book_; }

private:
    struct Point { i64 offset; bool signal; i64 value; };
    struct Mid { i64 ts, mid2; };
    static constexpr i64 kVolWindow = 60'000;

    bool visible(i64 ts, i64 cut) const { return config_.strict ? ts < cut : ts <= cut; }

    i64 mid_at(i64 cut) const {
        const auto it = std::ranges::partition_point(mids_, [&](const Mid& m) { return visible(m.ts, cut); });
        return it == mids_.begin() ? 0 : std::prev(it)->mid2;
    }

    void sample(const Point& p, i64 cut) {
        const bool valid = book_.valid();
        if (!p.signal) {
            Execution x{grid_, p.value, quality_.last_ts, valid, {}, {}};
            if (valid)
                for (int i = 0; i < 2; ++i) {
                    x.buy[i] = walk(book_.asks, config_.order >> i);
                    x.sell[i] = walk(book_.bids, config_.order >> i);
                }
            return on_execution_(x);
        }
        Signal s{};
        s.t = grid_;
        s.delay = p.value;
        s.source_ts = quality_.last_ts;
        s.valid = valid;
        s.warm = !mids_.empty() && visible(mids_.front().ts, cut - kVolWindow);
        if (valid) {
            const Level b = book_.bids.best(), a = book_.asks.best();
            s.bid = b.px, s.bid_qty = b.qty, s.ask = a.px, s.ask_qty = a.qty;
            s.bid_depth = depth(book_.bids), s.ask_depth = depth(book_.asks);
            s.mid2 = book_.mid2();
        }
        if (valid && s.warm) {
            s.mid2_100ms = mid_at(cut - 100);
            s.mid2_1s = mid_at(cut - 1000);
            double sum = 0;
            i64 later = s.mid2;
            for (i64 k = 1; k <= 60; ++k) {
                const i64 earlier = mid_at(cut - 1000 * k);
                const double r = 1e4 * static_cast<double>(later - earlier) / static_cast<double>(earlier);
                sum += r * r;
                later = earlier;
            }
            s.vol_bp = std::sqrt(sum / 60);
        }
        on_signal_(s);
    }

    Config config_;
    OnSignal on_signal_;
    OnExecution on_execution_;
    std::vector<Point> points_;
    std::size_t next_ = 0;
    i64 grid_ = 0;
    Book<Side> book_;
    std::deque<Mid> mids_;
    Quality quality_;
};

}  // namespace replay
