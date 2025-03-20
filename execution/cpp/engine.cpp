// engine sample <instrument> <order units> <delays> <waits> [strict] [map]  < raw lines  > csv
// engine bench <instrument> <max lines>  < raw lines
#include "book.hpp"

#include <chrono>
#include <cstdio>
#include <cstring>
#include <iostream>
#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#endif

using namespace replay;

namespace {

template <class F>
void for_each_line(F&& f) {  // f returns false to stop
    std::vector<char> buffer(1 << 22);
    std::size_t have = 0;
    while (true) {
