#include "ios_wave4.h"
#include <cstring>
#include <istream>
#include <string>

namespace {
// Access protected standard streambuf operations via member pointers. The real
// object is 267's libc++ stringbuf, never cast it to a derived type.
struct Window : std::streambuf {
    static char *begin(std::streambuf &b) { return (b.*&Window::gptr)(); }
    static char *end(std::streambuf &b) { return (b.*&Window::egptr)(); }
    static void consume(std::streambuf &b, int count) { (b.*&Window::gbump)(count); }
};
#ifdef __APPLE__
static_assert(sizeof(std::string) == 24, "267 requires the Apple libc++ string ABI");
#endif
}

// Return the number of bytes consumed including LF, or zero with input and
// output untouched. Empty lines, CR, embedded NUL and UTF-8 remain byte exact.
// EOF, stream errors, sentry side effects and split buffers stay with the game.
extern "C" unsigned w4_read_line(void *stream, void *line) {
    if (!stream || !line) return 0;
    auto &in = *static_cast<std::istream *>(stream);
    auto &out = *static_cast<std::string *>(line);
    if (!in.good() || in.tie() || in.exceptions() != std::ios::goodbit || !in.rdbuf()) return 0;
    auto &buffer = *in.rdbuf();
    const char *p = Window::begin(buffer);
    const char *end = Window::end(buffer);
    if (!p || !end || p >= end) return 0;
    constexpr size_t limit = 1024 * 1024;
    const size_t available = static_cast<size_t>(end - p);
    const auto *lf = static_cast<const char *>(std::memchr(p, '\n', available < limit ? available : limit));
    if (!lf) return 0;
    const auto size = static_cast<unsigned>(lf - p);
    try {
        out.assign(p, size);
    } catch (...) {
        return 0;  // string::assign has the strong exception guarantee.
    }
    Window::consume(buffer, static_cast<int>(size + 1));
    return size + 1;
}
