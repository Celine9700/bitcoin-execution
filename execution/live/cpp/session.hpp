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
