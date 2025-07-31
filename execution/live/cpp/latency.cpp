// latency each <instrument> <max lines>  < raw lines   time of every single message, by stage
// latency memory <instrument>            < raw lines   peak memory of a full streaming replay
#include "../../cpp/book.hpp"

#include <chrono>
#include <cstdio>
#include <iostream>
#include <x86intrin.h>
#ifdef _WIN32
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <psapi.h>
#include <fcntl.h>
#include <io.h>
#else
#include <sys/resource.h>
#endif

using namespace replay;

namespace {

// The processor's cycle counter resolves about 20 ns. The Windows clock only resolves 100 ns.
std::uint64_t ticks() {
    unsigned cpu;
    const auto t = __rdtscp(&cpu);
    _mm_lfence();
    return t;
}

double ns_per_tick() {
    using Clock = std::chrono::steady_clock;
