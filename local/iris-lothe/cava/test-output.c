// Compare the wire format to CAVA and count actual calls at its output boundary.
#include "output/raw.h"
#include <assert.h>
#include <errno.h>
#include <limits.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>

static char captured[16384];
static size_t length, limit;
static int writes, interrupt, fail;

ssize_t capture(int fd, const void *data, size_t n) {
    assert(fd == STDOUT_FILENO);
    ++writes;
    if (interrupt) {
        interrupt = 0;
        errno = EINTR;
        return -1;
    }
    if (fail) {
        errno = EPIPE;
        return -1;
    }
    if (limit && n > limit) n = limit;
    assert(length + n <= sizeof captured);
    memcpy(captured + length, data, n);
    length += n;
    return n;
}

extern int original(int, int, int, int, int, char, char, int const *);

static void check(int bars, int bits, int max, char sep, char end, int *values) {
    char reference[sizeof captured];
    length = writes = 0;
    assert(original(bars, STDOUT_FILENO, bits != 0, bits, max, sep, end, values) == 0);
    size_t expected = length;
    memcpy(reference, captured, expected);
    if (limit) interrupt = 1;
    length = writes = 0;
    assert(print_raw_out(bars, STDOUT_FILENO, bits != 0, bits, max, sep, end, values) == 0);
    assert(length == expected && !memcmp(reference, captured, length));
    if (!bits && !limit && bars <= 320) assert(writes == 1);
}

int main(void) {
    int values[512] = {0, 1, 9, 10, 99, 100, 999, 1000, 1001, 65535};
    for (int i = 10; i < 512; ++i) values[i] = (i * 79) % 1071;
    check(50, 0, 1000, ';', '\n', values);
    check(2, 0, 1, ',', '|', values);
    check(319, 0, 256, 0, '\n', values);
    check(512, 0, 1000, ';', '\n', values);
    check(50, 8, 255, 0, 0, values);
    check(50, 16, 65535, 0, 0, values);
    for (int i = 0; i < 320; ++i) values[i] = INT_MAX;
    check(320, 0, INT_MAX, ';', '\n', values);
    limit = 13;
    check(50, 0, 1000, ';', '\n', values);
    fail = 1;
    assert(print_raw_out(50, STDOUT_FILENO, 0, 0, 1000, ';', '\n', values) == -2);
    puts("PASS exact frame bytes, write count, partial writes and errors");
}
