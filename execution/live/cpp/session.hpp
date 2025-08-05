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
