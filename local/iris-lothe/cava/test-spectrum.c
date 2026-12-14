// Feed identical interleaved samples to both FFT planners, independent of pipe timing.
#include "cavacore.h"
#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>

extern struct cava_plan *measured_init(int, unsigned int, int, int, double, int, int);

int main(void) {
    double input[1600], a[50] = {0}, b[50] = {0};
    int significant = 0;
    for (int rate = 44100; rate <= 48000; rate += 3900) {
        fftw_forget_wisdom();
        struct cava_plan *ref = measured_init(25, rate, 2, 1, 0.2, 50, 10000);
        fftw_forget_wisdom();
        struct cava_plan *opt = cava_init(25, rate, 2, 1, 0.2, 50, 10000);
        assert(!ref->status && !opt->status);
        int size = rate / 60;
        for (int frame = 0; frame < 180; ++frame) {
            for (int j = 0; j < size; ++j) {
                double t = 2 * M_PI * (frame * size + j) / rate;
                double volume = frame >= 120 && frame < 150 ? 0 : 17000;
                input[j*2] = volume * sin(t * (frame < 90 ? 120 : 1000));
                input[j*2+1] = volume * sin(t * (frame < 90 ? 5000 : 80));
            }
            cava_execute(input, size * 2, a, ref);
            cava_execute(input, size * 2, b, opt);
            for (int k = 0; k < 50; ++k) {
                assert(isfinite(a[k]) && isfinite(b[k]));
                assert(fabs(a[k] - b[k]) < 1e-8);
                assert(lround(a[k] * 1000) == lround(b[k] * 1000));
                if (a[k] > 0.1) significant++;
            }
        }
        cava_destroy(ref);
        cava_destroy(opt);
        free(ref);
        free(opt);
    }
    assert(significant > 100);
    puts("PASS spectrum at 44100 and 48000 Hz, stereo, tones and silence");
}
