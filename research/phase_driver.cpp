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
