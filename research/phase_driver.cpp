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
