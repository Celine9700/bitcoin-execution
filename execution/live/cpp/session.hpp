// Split one order into smaller trades while replaying a recorded order book.
// The client pauses if the feed breaks. Using the recording's timestamps
// makes each run repeatable, even when we simulate a disconnect.
#pragma once
#include "../../cpp/book.hpp"

#include <map>

namespace live {

using replay::Event;
using replay::Fill;
using replay::i64;
using Book = replay::Book<replay::FlatSide>;

struct Message {
    i64 seq{}, prev{};  // each update names the one before it, as OKX's live feed does
    Event event;
};

struct Fault {
    enum Kind { drop, duplicate, stall, cut } kind;
    i64 at, length;  // ms. drop and duplicate hit the first message from `at`
};

enum class Halt { none, no_book, stale, crossed };

// The client's copy of the book. It trusts nothing between a gap and the next snapshot.
class Client {
public:
    enum class Action { none, resubscribe };

    Action receive(const Message& m) {
        if (m.event.snapshot) {
            if (live_ && m.seq <= seq_) return ++duplicates, Action::none;
            recoveries += lost_;
            lost_ = false;
            live_ = true;
        } else if (!live_) {
            ++ignored;
            if (lost_) return Action::none;  // already asked
            lost_ = true;                    // An update arrived before the first snapshot.
            return Action::resubscribe;
        } else if (m.seq <= seq_) {
            return ++duplicates, Action::none;
        } else if (m.prev != seq_) {
            ++gaps;
            lose();
            return Action::resubscribe;
        }
        book_.apply(m.event);
        seq_ = m.seq;
        ts_ = m.event.ts;
        return Action::none;
    }
    void lose() {
        live_ = false;
        lost_ = true;
    }
    Halt halt(i64 now, i64 max_age) const {
        if (!live_) return Halt::no_book;
        if (now - ts_ > max_age) return Halt::stale;  // age of the data itself, so a slow feed counts too
        if (!book_.valid()) return Halt::crossed;
        return Halt::none;
    }
    bool live() const { return live_; }
    i64 seq() const { return seq_; }
    const Book& book() const { return book_; }

    i64 duplicates = 0, gaps = 0, recoveries = 0, ignored = 0;

private:
    Book book_;
    i64 seq_ = 0, ts_ = 0;
    bool live_ = false, lost_ = false;
};

struct Settings {
    bool buy = true;
    i64 size = 0, start = 0, duration = 300'000, slices = 30;
    i64 feed_delay = 50, order_delay = 50, report_delay = 50, resubscribe_delay = 200, resubscribe_timeout = 1000;
    i64 tick = 100, max_age = 1000;
    i64 sweep = 5000, sweep_bp = 10;  // near the deadline, accept a price this much worse
    i64 max_order = std::numeric_limits<i64>::max();
    i64 opening_position = 0, max_position = std::numeric_limits<i64>::max();  // limit on either side of zero
    std::vector<Fault> faults;
};

struct Order {
    enum State { sent, filled, partial, unfilled } state = sent;
    i64 id{}, sent_ts{}, seq{}, seen_bid{}, seen_ask{}, qty{}, limit{};
    i64 done_qty{}, done_notional{}, known_ts{};
};

struct Result {
    std::vector<Order> orders;
    i64 position{}, cash{};                    // from the reports the client received. cash in ticks * size units
    i64 exchange_position{}, exchange_cash{};  // the exchange's own record
    i64 done{}, halted_ticks[4]{}, limited_ticks{}, messages{}, arrival_mid2{};
    i64 duplicates{}, gaps{}, recoveries{}, resubscribes{};
    bool books_agree{};
};

// Take displayed liquidity no worse than `limit`. What is left is cancelled at once.
// `taken` remembers size this session already used at each price.
template <class Side>
Fill take(const Side& side, i64 qty, i64 limit, bool buy, std::map<i64, i64>& taken) {
    Fill out;
    side.visit([&](const replay::Level& x) {
        if (buy ? x.px > limit : x.px < limit) return false;
        i64& used = taken[x.px];
        const i64 n = std::min(std::max<i64>(x.qty - used, 0), qty - out.filled);
        used += n;
        out.filled += n;
        out.notional += n * x.px;
        return out.filled < qty;
    });
    return out;
}

class Session {
public:
    explicit Session(Settings s) : s_(std::move(s)) {
        if (s_.size <= 0 || s_.slices <= 0 || s_.duration <= 0 || s_.max_order <= 0 || s_.tick <= 0)
            throw std::runtime_error("size, slices, duration, tick and order limit must be positive");
        for (const i64 delay : {s_.feed_delay, s_.order_delay, s_.report_delay, s_.resubscribe_delay, s_.resubscribe_timeout,
                                s_.max_age, s_.sweep, s_.sweep_bp, s_.max_position})
            if (delay < 0) throw std::runtime_error("delays and limits cannot be negative");
        for (const Fault& f : s_.faults)
            if (f.length < 0) throw std::runtime_error("a fault cannot have a negative length");
        if (s_.opening_position > s_.max_position || s_.opening_position < -s_.max_position) throw std::runtime_error("opening position is over the limit");
        r_.position = r_.exchange_position = s_.opening_position;
        fault_done_.resize(s_.faults.size());
        push(s_.start, Timer{});
        for (const Fault& f : s_.faults)
            if (f.kind == Fault::cut) push(f.at, Lost{});
    }

    bool finished(i64 ts) const { return ts > s_.start + s_.duration + 10'000; }

    void on_event(const Event& e) {
        if (e.ts < last_ts_) throw std::runtime_error("time went backwards");
        if (seq_ == 0 && !e.snapshot) throw std::runtime_error("stream must start with a snapshot");
        run_until(e.ts);
        last_ts_ = e.ts;
        exchange_.apply(e);
        // The recording doesn't include our trades. To avoid filling the same quantity
        // twice, keep subtracting it until the feed updates that price or sends a snapshot.
        if (e.snapshot) taken_.clear();
        for (const auto& x : s_.buy ? e.asks : e.bids) taken_.erase(x.px);
        const i64 prev = seq_++;
        ++r_.messages;
        send({seq_, prev, e}, e.ts);
    }

    Result finish() {
        run_until(last_ts_ + 60'000, true);  // deliver what is still on its way, without new decisions
        r_.duplicates = client_.duplicates, r_.gaps = client_.gaps, r_.recoveries = client_.recoveries;
        r_.books_agree = client_.live() && client_.seq() == seq_ && same(client_.book().bids, exchange_.bids) &&
                         same(client_.book().asks, exchange_.asks);
        if (r_.position != r_.exchange_position || r_.cash != r_.exchange_cash)
            throw std::runtime_error("client and exchange disagree on position or cash");
        return r_;
    }

private:
    struct Timer {};
    struct Subscribe {};
    struct Retry { i64 request; };
    struct Lost {};
    struct Arrive { std::size_t order; };
    struct Report { std::size_t order; };
    struct Item {
        i64 ts, n;
        i64 connection = 0;  // messages die with the connection that carried them
        enum Kind { deliver, timer, subscribe, retry, lost, arrive, report } kind;
        std::size_t value;
        Message message;
        bool operator>(const Item& o) const { return ts != o.ts ? ts > o.ts : n > o.n; }
    };

    void push(i64 ts, Timer) { put({ts, n_++, 0, Item::timer, 0, {}}); }
    void push(i64 ts, Subscribe) { put({ts, n_++, 0, Item::subscribe, 0, {}}); }
    void push(i64 ts, Retry r) { put({ts, n_++, 0, Item::retry, static_cast<std::size_t>(r.request), {}}); }
    void push(i64 ts, Lost) { put({ts, n_++, 0, Item::lost, 0, {}}); }
    void push(i64 ts, Arrive a) { put({ts, n_++, 0, Item::arrive, a.order, {}}); }
    void push(i64 ts, Report p) { put({ts, n_++, 0, Item::report, p.order, {}}); }
    void put(Item x) {
        queue_.push_back(std::move(x));
        std::ranges::push_heap(queue_, std::greater<>{});
    }

    // The end of any outage covering `ts`, or `ts` itself.
    i64 connected(i64 ts) const {
        for (const auto& f : s_.faults)
            if (f.kind == Fault::cut && ts >= f.at && ts < f.at + f.length) return connected(f.at + f.length);
        return ts;
    }

    void send(Message m, i64 ts) {
        int copies = 1;
        i64 arrives = ts + s_.feed_delay;
        for (std::size_t i = 0; i < s_.faults.size(); ++i) {
            const Fault& f = s_.faults[i];
            if (ts < f.at) continue;
            if ((f.kind == Fault::drop || f.kind == Fault::duplicate) && !fault_done_[i]) {
                fault_done_[i] = true;
                copies = f.kind == Fault::drop ? 0 : 2;
            } else if (f.kind == Fault::stall && ts < f.at + f.length) {
                arrives = std::max(arrives, f.at + f.length);
            } else if (f.kind == Fault::cut && ts < f.at + f.length) {
                copies = 0;
            }
        }
        // A delayed message holds up later messages on the same connection.
        channel_ = std::max(channel_, arrives);
        for (int i = 0; i < copies; ++i) put({channel_, n_++, connection_, Item::deliver, 0, m});
    }

    void subscribe(i64 now) {  // ask again if the answer never arrives
        ++r_.resubscribes;
        ++request_;
        push(connected(now + s_.resubscribe_delay), Subscribe{});
        push(now + s_.resubscribe_delay + s_.resubscribe_timeout, Retry{request_});
    }

    void run_until(i64 ts, bool closing = false) {
        while (!queue_.empty() && queue_.front().ts < ts) {
            std::ranges::pop_heap(queue_, std::greater<>{});
            const Item x = std::move(queue_.back());
            queue_.pop_back();
            switch (x.kind) {
                case Item::deliver:
                    if (x.connection == connection_ && client_.receive(x.message) == Client::Action::resubscribe) subscribe(x.ts);
                    break;
                case Item::lost:
                    client_.lose();
                    ++connection_;
                    channel_ = 0;
                    subscribe(connected(x.ts));  // as soon as the line is back
                    break;
                case Item::subscribe: snapshot(x.ts); break;
                case Item::retry:
                    if (!client_.live() && static_cast<i64>(x.value) == request_) subscribe(x.ts);
                    break;
                case Item::timer:
                    if (!closing) decide(x.ts);
                    break;
                case Item::arrive: match(x.value, x.ts); break;
                case Item::report: learn(x.value, x.ts); break;
            }
        }
    }

    void snapshot(i64 now) {  // the exchange answers with its whole current book
        if (seq_ == 0) return;
        Event e{now, true, {}, {}};
        exchange_.asks.visit([&](const replay::Level& x) { return e.asks.push_back(x), true; });
        exchange_.bids.visit([&](const replay::Level& x) { return e.bids.push_back(x), true; });
        send({seq_, -1, std::move(e)}, now);
    }

    void decide(i64 now) {
        const i64 end = s_.start + s_.duration;
        if (now >= end) return;  // the deadline: nothing new, and what is missing is reported
        push(now + s_.tick, Timer{});
        if (pending_ != 0) return;  // one order at a time, including one whose outcome is still unknown
        const i64 slice = (now - s_.start) * s_.slices / s_.duration + 1;
        const i64 due = slice == s_.slices ? s_.size : s_.size / s_.slices * slice;
        i64 qty = std::min(due - r_.done, s_.max_order);
        if (qty <= 0) return;
        const Halt h = client_.halt(now, s_.max_age);
        if (h != Halt::none) {
            ++r_.halted_ticks[static_cast<int>(h)];
            return;
        }
        // A trade can close a position and then open one in the other direction.
        // If the allowed quantity exceeds the range of i64, skip the subtraction to avoid overflow.
        const i64 held = s_.buy ? r_.position : -r_.position;
        const bool unlimited = held < 0 && s_.max_position > std::numeric_limits<i64>::max() + held;
        if (!unlimited) qty = std::min(qty, s_.max_position - held);
        if (qty <= 0) {
            ++r_.limited_ticks;
            return;
        }
        const i64 bid = client_.book().bids.best().px, ask = client_.book().asks.best().px;
        if (r_.arrival_mid2 == 0) r_.arrival_mid2 = bid + ask;
        i64 limit = s_.buy ? ask : bid;
        if (now >= end - s_.sweep) limit += (s_.buy ? 1 : -1) * (limit * s_.sweep_bp / 10'000);
        pending_ = qty;
        r_.orders.push_back({Order::sent, static_cast<i64>(r_.orders.size()) + 1, now, client_.seq(), bid, ask, qty, limit, 0, 0, 0});
        push(now + s_.order_delay, Arrive{r_.orders.size() - 1});
    }

    void match(std::size_t i, i64 now) {
        if (connected(now) != now) {  // the request waits for the line and is then refused as too old
            push(connected(connected(now) + s_.report_delay), Report{i});
            return;
        }
        Order& o = r_.orders[i];
        if (exchange_.valid()) {
            const Fill f = s_.buy ? take(exchange_.asks, o.qty, o.limit, true, taken_)
                                  : take(exchange_.bids, o.qty, o.limit, false, taken_);
            matched_.push_back({i, f});
            r_.exchange_position += s_.buy ? f.filled : -f.filled;
            r_.exchange_cash += s_.buy ? -f.notional : f.notional;
        }
        push(connected(now + s_.report_delay), Report{i});
    }

    void learn(std::size_t i, i64 now) {
        Order& o = r_.orders[i];
        if (!matched_.empty() && matched_.back().first == i) {
            o.done_qty = matched_.back().second.filled;
            o.done_notional = matched_.back().second.notional;
        }
        o.state = o.done_qty == o.qty ? Order::filled : o.done_qty > 0 ? Order::partial : Order::unfilled;
        o.known_ts = now;
        r_.position += s_.buy ? o.done_qty : -o.done_qty;
        r_.cash += s_.buy ? -o.done_notional : o.done_notional;
        r_.done += o.done_qty;
        pending_ = 0;
    }

    template <class Side>
    static bool same(const Side& a, const Side& b) {
        std::vector<replay::Level> x, y;
        a.visit([&](const replay::Level& l) { return x.push_back(l), true; });
        b.visit([&](const replay::Level& l) { return y.push_back(l), true; });
        return x == y;
    }

    Settings s_;
    Result r_;
    Book exchange_;
    Client client_;
    std::vector<Item> queue_;
    std::vector<char> fault_done_;
    std::vector<std::pair<std::size_t, Fill>> matched_;
    std::map<i64, i64> taken_;
    i64 seq_ = 0, n_ = 0, last_ts_ = 0, channel_ = 0, connection_ = 0, pending_ = 0, request_ = 0;
};

}  // namespace live
