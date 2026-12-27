/* Host-only unresolved helpers for the score regression. They are not on the
 * Style 8 score path; the production Android build resolves them in the
 * generated 25G83 assembly. */
#include "apple_schedule.h"

double am_apple_automation_ramp_value(const AmAppleAutomationRamp *ramp,
                                      const AmAppleAutomationMath *math, double time) {
    (void)math;
    if (!ramp) return 0.0;
    if (time <= ramp->start_time) return ramp->start_value;
    if (time >= ramp->end_time) return ramp->end_value;
    double span = ramp->end_time - ramp->start_time;
    if (!(span > 0.0)) return ramp->end_value;
    return ramp->start_value + (ramp->end_value - ramp->start_value)
            * (time - ramp->start_time) / span;
}

int am_apple_infer_loudness_frequency(unsigned long count, double duration, double *frequency) {
    (void)count; (void)duration; (void)frequency;
    return 0;
}

double am_apple_quantize_segment_bpm(long long intervals, double elapsed) {
    (void)intervals; (void)elapsed;
    return 0.0;
}
