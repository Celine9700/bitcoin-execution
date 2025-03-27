// Hand-calculated cases plus a randomized comparison of the two book versions.
#include "book.hpp"

#include <cstdio>
#include <random>

using namespace replay;

static int failures = 0;
#define CHECK(x) \
