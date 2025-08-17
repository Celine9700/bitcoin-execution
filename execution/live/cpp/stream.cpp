// stream <instrument> buy|sell <size units> <start ms> key=value... [fault=kind:at ms:length ms]... < raw lines
// Works one parent order through a recorded book. Prints a line per order, then a summary.
#include "session.hpp"

#include <cstdio>
#include <iostream>
#include <map>
#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#endif

using namespace live;

int main(int argc, char** argv) try {
#ifdef _WIN32
    _setmode(_fileno(stdin), _O_BINARY);
#endif
    const std::vector<std::string> args(argv + 1, argv + argc);
    if (args.size() < 4 || (args[1] != "buy" && args[1] != "sell")) throw std::runtime_error("usage: stream <instrument> buy|sell <size> <start> ...");
    Settings s;
    s.buy = args[1] == "buy";
    const auto number = [](std::string_view x) {
        const bool negative = x.starts_with('-');
        return (negative ? -1 : 1) * replay::parse_decimal(x.substr(negative), 0);
    };
    s.size = number(args[2]);
    s.start = number(args[3]);
    const std::map<std::string, i64*> keys{{"duration", &s.duration}, {"slices", &s.slices}, {"max_order", &s.max_order},
                                           {"max_position", &s.max_position}, {"opening_position", &s.opening_position},
                                           {"max_age", &s.max_age}, {"feed_delay", &s.feed_delay}, {"order_delay", &s.order_delay}};
    const std::map<std::string, Fault::Kind> kinds{{"drop", Fault::drop}, {"duplicate", Fault::duplicate}, {"stall", Fault::stall}, {"cut", Fault::cut}};
    for (std::size_t i = 4; i < args.size(); ++i) {
        const auto eq = args[i].find('=');
        const std::string key = args[i].substr(0, eq), value = eq == std::string::npos ? "" : args[i].substr(eq + 1);
        if (key == "fault") {
            const auto a = value.find(':'), b = value.find(':', a + 1);
            if (b == std::string::npos) throw std::runtime_error("fault needs kind:at:length");
            s.faults.push_back({kinds.at(value.substr(0, a)), number(value.substr(a + 1, b - a - 1)), number(value.substr(b + 1))});
        } else {
            *keys.at(key) = number(value);
        }
    }
    Session session(s);
    replay::LineParser parser(args[0]);
    Event event;
    std::string line;
    std::ios::sync_with_stdio(false);
    while (std::getline(std::cin, line)) {
        parser.parse(line, event);
        if (session.finished(event.ts)) break;
        session.on_event(event);
    }
    const Result r = session.finish();
    using ll = long long;
    const char* states[] = {"sent", "filled", "partial", "unfilled"};
    std::printf("order,sent_ts,known_ts,state,qty,filled,notional,limit,seen_seq,seen_bid,seen_ask\n");
    for (const Order& o : r.orders)
        std::printf("%lld,%lld,%lld,%s,%lld,%lld,%lld,%lld,%lld,%lld,%lld\n", ll(o.id), ll(o.sent_ts), ll(o.known_ts), states[o.state],
                    ll(o.qty), ll(o.done_qty), ll(o.done_notional), ll(o.limit), ll(o.seq), ll(o.seen_bid), ll(o.seen_ask));
    std::printf("# messages=%lld duplicates=%lld gaps=%lld resubscribes=%lld recoveries=%lld books_agree=%d\n", ll(r.messages),
                ll(r.duplicates), ll(r.gaps), ll(r.resubscribes), ll(r.recoveries), r.books_agree);
    std::printf("# halted_no_book=%lld halted_stale=%lld halted_crossed=%lld limited=%lld\n", ll(r.halted_ticks[1]),
                ll(r.halted_ticks[2]), ll(r.halted_ticks[3]), ll(r.limited_ticks));
    std::printf("# done=%lld missing=%lld position=%lld cash=%lld arrival_mid2=%lld\n", ll(r.done), ll(s.size - r.done),
                ll(r.position), ll(r.cash), ll(r.arrival_mid2));
} catch (const std::exception& e) {
    std::cerr << "stream: " << e.what() << '\n';
    return 1;
}
