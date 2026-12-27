/* Host-native gate for .249.
 *
 * The production Android build links the 25G83 ARM64 filter assembly and the
 * Android JNI bridge. This executable runs the same portable C DSP on the host
 * so test-host.ps1 can no longer skip the native stretcher/reverb paths. Only
 * two ARM64-only helpers are replaced here:
 *   - am_apple_style8_filter_process: a direct biquad using the generated
 *     coefficients (the Android build uses style8_filter.generated.S);
 *   - am_apple_automation_ramp_value: linear interpolation for the linear
 *     reverb/send automations used by styles 33/44 (all curve_tag 128).
 * Everything else (NewTimePitch, AUReverb2/reverb_stereo, smart return layout,
 * style8 score) is the production source.
 */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "apple_schedule.h"
#include "new_time_pitch_stream.h"
#include "smart_reverb_return.h"

static int failures;

static double host_exp10(double value) {
    return pow(10.0, value);
}

static void require(int condition, const char *message) {
    if (!condition) {
        fprintf(stderr, "FAIL: %s\n", message);
        failures++;
    }
}

double am_apple_automation_ramp_value(const AmAppleAutomationRamp *ramp,
                                      const AmAppleAutomationMath *math, double time) {
    (void)math;
    if (!ramp) return 0.0;
    if (time <= ramp->start_time) return ramp->start_value;
    if (time >= ramp->end_time) return ramp->end_value;
    double span = ramp->end_time - ramp->start_time;
    if (!(span > 0.0)) return ramp->end_value;
    double x = (time - ramp->start_time) / span;
    return ramp->start_value + (ramp->end_value - ramp->start_value) * x;
}

int am_apple_fallback_regions(double outgoing, double incoming, double out[4]) {
    (void)outgoing; (void)incoming; (void)out;
    return 0;
}

int am_apple_infer_loudness_frequency(unsigned long count, double duration, double *frequency) {
    (void)count; (void)duration; (void)frequency;
    return 0;
}

double am_apple_quantize_segment_bpm(long long intervals, double elapsed) {
    (void)intervals; (void)elapsed;
    return 0.0;
}

void am_apple_style8_filter_process(int frames, const float *input, int input_stride,
                                   float *output, int output_stride, const double c[5],
                                   double input_history[2], double output_history[2]) {
    double x1 = input_history[0], x2 = input_history[1];
    double y1 = output_history[0], y2 = output_history[1];
    for (int i = 0; i < frames; ++i) {
        double x = input[i * input_stride];
        double y = c[2] * x + c[3] * x1 + c[4] * x2 - c[0] * y1 - c[1] * y2;
        x2 = x1; x1 = x;
        y2 = y1; y1 = y;
        output[i * output_stride] = (float)y;
    }
    input_history[0] = x1;
    input_history[1] = x2;
    output_history[0] = y1;
    output_history[1] = y2;
}

static void verify_pitch_pre_roll(void) {
    const int rates[] = {44100, 48000};
    const int window = 4096;
    for (unsigned r = 0; r < sizeof(rates) / sizeof(rates[0]); ++r) {
        AmNewTimePitchStream stream;
        require(am_new_time_pitch_stream_init(&stream, window, 2) == 1, "stream init");
        short pcm[4096 * 2];
        for (int i = 0; i < 4096 * 2; ++i) pcm[i] = (short)(9000 * sin(i * 0.017));

        require(am_new_time_pitch_stream_queue(&stream, pcm, window - 1) == (unsigned)(window - 1),
                "queue below window");
        require(am_new_time_pitch_stream_process(&stream, 1.0) == 0,
                "available < window must return 0");
        require(am_new_time_pitch_stream_queue(&stream, pcm, 1) == 1, "queue final frame");
        unsigned advance = am_new_time_pitch_stream_process(&stream, 1.0);
        require(advance == 512, "window/hop advance at unity");
        short out[512 * 2];
        require(am_new_time_pitch_stream_drain(&stream, out, 512) == 512,
                "first hop published");
        int nonzero = 0;
        for (int i = 0; i < 512 * 2; ++i) if (out[i] != 0) nonzero++;
        require(nonzero > 512, "first hop must contain live samples, not zeros");

        /* Every queued frame is accounted for: queue returns the exact count,
         * process consumes a positive hop, and a second process consumes the
         * remaining input instead of dropping/zero-padding it. */
        unsigned queued = am_new_time_pitch_stream_queue(&stream, pcm, window);
        require(queued == window, "full window accepted");
        require(am_new_time_pitch_stream_process(&stream, 1.0329024400399736) > 0,
                "rate hop after full window");
        require(stream.consumed <= stream.queued, "consumed cannot exceed queued");
    }
    printf("PASS: native stretcher waits for a full window and publishes the first hop\n");
}

static double rms_delta_energy(const float *a, const float *b, int frames) {
    double delta = 0.0, base = 0.0;
    for (int i = 0; i < frames * 2; ++i) {
        double d = (double)a[i] - (double)b[i];
        delta += d * d;
        base += (double)a[i] * (double)a[i];
    }
    return base > 0.0 ? sqrt(delta / base) : 0.0;
}

static void verify_smart_reverb(void) {
    const int rate = 44100;
    const int frames = 2048;
    const AmAppleTimeRange regions[2] = {{100.0, 110.0}, {0.0, 10.0}};
    for (unsigned style = 33; style <= 44; style += 11) {
        AmAppleSmartAutomation automations[AM_APPLE_SMART_MAX_AUTOMATIONS];
        int count = am_apple_smart_automations(style, regions, automations);
        require(count > 0, "style 33/44 automations");
        AmAppleSmartReverbSample sample;
        require(am_apple_smart_reverb_sample(automations, count, 100.0, &sample) == 1,
                "reverb sample at start");
        require(sample.send_gain == 0.0f && sample.return_gain == 0.0f,
                "reverb starts dry");
        require(am_apple_smart_reverb_sample(automations, count, 102.0, &sample) == 1,
                "reverb sample after send ramp");
        require(sample.send_gain > 0.7f, "send gain reaches 0.75 within 2 s");
        require(am_apple_smart_reverb_sample(automations, count, 110.0, &sample) == 1,
                "reverb sample at end");
        require(sample.reverb.wet_percent == 100.0f && sample.return_gain == 1.0f,
                "reverb reaches full wet/return");

        const AmAppleAutomationRamp *send = 0;
        for (int i = 0; i < count; ++i) {
            if (automations[i].lane == 0 && automations[i].parameter == AM_APPLE_SMART_SEND_GAIN)
                send = &automations[i].ramp;
        }
        require(send != 0, "send ramp present");

        struct tahoe_smart_reverb_return state;
        memset(&state, 0, sizeof(state));
        const AmAppleFilterMath math = {host_exp10, cos, sin};
        size_t storage_frames = tahoe_smart_reverb_return_layout(
                &state, rate, &sample, &math);
        require(storage_frames > 0, "reverb layout");
        float *storage = calloc(storage_frames, sizeof(float));
        require(storage != 0, "reverb storage");

        float input[frames * 2], output[frames * 2];
        memset(input, 0, sizeof(input));
        input[0] = 0.8f;
        input[1] = -0.8f;
        for (int i = 1; i < frames; ++i) {
            input[2 * i] = (float)(0.15 * sin(i * 0.031));
            input[2 * i + 1] = (float)(-0.15 * sin(i * 0.047));
        }
        memcpy(output, input, sizeof(input));
        require(am_apple_smart_reverb_sample(automations, count, 105.0, &sample) == 1,
                "reverb sample inside window");
        require(tahoe_smart_reverb_pcm(&state, &sample, send, storage, storage_frames,
                        output, frames, 4, 105 * rate, 100 * rate, 110 * rate) == 1,
                "smart reverb PCM");
        double delta = rms_delta_energy(input, output, frames);
        require(delta > 0.01, "style 33/44 reverb deltaRms > 0.01");
        free(storage);
    }

    AmAppleSmartAutomation dry[AM_APPLE_SMART_MAX_AUTOMATIONS];
    AmAppleSmartReverbSample dry_sample;
    require(am_apple_smart_automations(3, regions, dry) == 0, "style 3 has no outgoing reverb");
    require(am_apple_smart_reverb_sample(dry, 0, 105.0, &dry_sample) == 0,
            "style 3 cannot instantiate reverb");
    int four = am_apple_smart_automations(4, regions, dry);
    require(four >= 0, "style 4 catalog");
    require(am_apple_smart_reverb_sample(dry, four, 105.0, &dry_sample) == 0,
            "style 4 has no outgoing reverb return");
    printf("PASS: native smart reverb returns energy for styles 33/44 and stays dry for 3/4\n");
}

static void verify_smart_reverb_tail(void) {
    const int rate = 44100;
    const int frames = 4096;
    const AmAppleTimeRange regions[2] = {{100.0, 110.0}, {0.0, 10.0}};
    AmAppleSmartAutomation automations[AM_APPLE_SMART_MAX_AUTOMATIONS];
    int count = am_apple_smart_automations(33, regions, automations);
    require(count > 0, "style 33 tail automations");
    const AmAppleAutomationRamp *send = 0;
    for (int i = 0; i < count; ++i) {
        if (automations[i].lane == 0 && automations[i].parameter == AM_APPLE_SMART_SEND_GAIN)
            send = &automations[i].ramp;
    }
    require(send != 0, "tail send ramp");

    struct tahoe_smart_reverb_return state;
    memset(&state, 0, sizeof(state));
    const AmAppleFilterMath math = {host_exp10, cos, sin};
    size_t storage_frames = tahoe_smart_reverb_return_layout_dynamic(
            &state, rate, automations, count, 100.0, &math);
    require(storage_frames > 0, "dynamic reverb layout");
    int64_t tail = tahoe_smart_reverb_tail_frames(&state, rate);
    require(tail >= (int64_t)rate * 5, "tail must retain at least five seconds");
    float *storage = calloc(storage_frames, sizeof(float));
    float *pcm = malloc((size_t)frames * 2 * sizeof(float));
    require(storage != 0 && pcm != 0, "tail buffers");

    const int64_t start = (int64_t)100 * rate;
    const int64_t effect_end = (int64_t)110 * rate;
    const int64_t tail_end = effect_end + tail;
    for (int64_t frame = start; frame < effect_end; frame += frames) {
        int chunk = effect_end - frame < frames ? (int)(effect_end - frame) : frames;
        for (int i = 0; i < chunk * 2; ++i) {
            pcm[i] = (float)(0.4 * sin((double)(frame * 2 + i) * 0.013));
        }
        require(tahoe_smart_reverb_pcm_dynamic(&state, send, storage, storage_frames,
                        pcm, chunk, 4, frame, start, effect_end, tail_end) == 1,
                "active dynamic reverb");
    }

    double tailRms[6];
    int samples = 0;
    for (int64_t frame = effect_end; frame < tail_end && samples < 6; frame += frames) {
        int chunk = tail_end - frame < frames ? (int)(tail_end - frame) : frames;
        // Dry-looking input after the effect window: a mixer leak would keep
        // this 0.5 DC level, while the real path only emits the wet tail.
        for (int i = 0; i < chunk * 2; ++i) pcm[i] = 0.5f;
        require(tahoe_smart_reverb_pcm_dynamic(&state, send, storage, storage_frames,
                        pcm, chunk, 4, frame, start, effect_end, tail_end) == 1,
                "tail dynamic reverb");
        double energy = 0.0;
        for (int i = 0; i < chunk * 2; ++i) energy += (double)pcm[i] * pcm[i];
        tailRms[samples++] = sqrt(energy / (double)(chunk * 2));
    }
    require(samples >= 4, "tail samples");
    require(tailRms[0] > 0.0 && tailRms[0] < 0.2, "tail must not leak the 0.5 dry input");
    require(tailRms[samples - 1] < tailRms[0], "tail must decay over time");
    require(tailRms[2] < tailRms[1] && tailRms[3] < tailRms[2], "tail decay is monotonic");

    /* Parameter generation: a low-decay change must rerun the decay stage
     * without clearing the delay rings. */
    AmAppleSmartAutomation changed[AM_APPLE_SMART_MAX_AUTOMATIONS];
    memcpy(changed, automations, sizeof(changed));
    for (int i = 0; i < count; ++i) {
        if (changed[i].parameter == AM_APPLE_SMART_LOW_DECAY) {
            changed[i].ramp.start_value = 5.0;
            changed[i].ramp.end_value = 3.0;
            changed[i].ramp.start_time = 100.0;
            changed[i].ramp.end_time = 110.0;
        }
    }
    struct tahoe_smart_reverb_return changed_state;
    memset(&changed_state, 0, sizeof(changed_state));
    require(tahoe_smart_reverb_return_layout_dynamic(&changed_state, rate, changed, count,
                    100.0, &math) > 0, "changed dynamic layout");
    float gain_before = changed_state.reverb.normalized_wet_gain;
    float changed_pcm[512 * 2];
    for (int i = 0; i < 512 * 2; ++i) changed_pcm[i] = 0.25f;
    require(tahoe_smart_reverb_pcm_dynamic(&changed_state, send, storage, storage_frames,
                    changed_pcm, 512, 4, (int64_t)100 * rate + 512, start, effect_end,
                    effect_end + tail) == 1, "generation render");
    require(changed_state.generation > 0, "low-decay change must advance generation");
    require(changed_state.reverb.normalized_wet_gain != gain_before,
            "generation change must recompute decay/wet normalization");

    free(pcm);
    free(storage);
    printf("PASS: dynamic reverb re-samples parameters and drains a full 5 s tail\n");
}

static void verify_style8_score(void) {
    AmAppleBarCompatibility bars = {0.5625, 1, 0};
    double score = am_apple_style8_score(169.94, 129, 0, bars, 1.0, 0);
    require(fabs(score - 5.79494) < 1e-4, "style8 2.5s candidate score");
    bars.scaled_ratio = 1.0;
    score = am_apple_style8_score(149.94, 129, 0, bars, 1.0, 0);
    require(fabs(score - 10.14994) < 1e-4, "style8 22.5s candidate score");
    bars.scaled_ratio = 0.75;
    score = am_apple_style8_score(194.08, 129, 0, bars, 1.0, 0);
    require(fabs(score - 7.69408) < 1e-4, "style8 5.67s candidate score");
    AmAppleBarCompatibility counted = {0};
    counted.bar_count = 8.0;
    counted.has_bar_count = 1;
    score = am_apple_style8_score(149.94, 129, 0, counted, 1.0, 0);
    require(fabs(score - 10.14994) < 1e-4, "style8 8-bar count score");
    counted.bar_count = 16.0;
    score = am_apple_style8_score(149.94, 129, 0, counted, 1.0, 0);
    require(fabs(score - 20.14994) < 1e-4, "style8 16-bar count score");
    counted.bar_score = 1.0;
    counted.has_bar_score = 1;
    score = am_apple_style8_score(149.94, 129, 0, counted, 1.0, 0);
    require(fabs(score - 10.14994) < 1e-4, "style8 normalized bar score");
    printf("PASS: native style8 score normalizes incoming bar count by 8\n");
}

static void verify_candidate_filters(void) {
    /* 25G83 0x27ecc98d0: outgoing endpoints stay on the four-bar grid. */
    const AmAppleDownbeat outgoing[] = {
        {{0, 0.0}, 0}, {{1, 0.5}, 1}, {{2, 1.0}, 2}, {{3, 1.5}, 3},
        {{4, 2.0}, 4}, {{5, 2.5}, 5}, {{6, 3.0}, 6}, {{7, 3.5}, 7}, {{8, 4.0}, 8}
    };
    long long phrase = 0;
    AmAppleDownbeat selected[8];
    unsigned long count = 0;
    require(am_apple_outgoing_end_downbeats(&phrase, outgoing, 9, 0.0, selected, 8, &count) == 1
                    && count == 2 && selected[0].bar_index == 4 && selected[1].bar_index == 8,
            "outgoing endpoints must stay on the four-bar grid");

    /* 25G83 0x27ecc9e40: only the first surviving section boundary below
     * minimum_bars is discarded. */
    const AmAppleDownbeat sections[] = {
        {{8, 4.0}, 8}, {{12, 6.0}, 12}, {{16, 8.0}, 16}, {{20, 10.0}, 20}
    };
    count = 0;
    require(am_apple_incoming_end_downbeats(sections, 4, 100.0, 16, selected, 8, &count) == 1
                    && count == 3 && selected[0].bar_index == 12 && selected[1].bar_index == 16
                    && selected[2].bar_index == 20,
            "incoming minimum_bars must discard only the first short boundary");

    /* 25G83 has no 16-bar upper cap: a bar-20 endpoint with lookback 16 is
     * legal and resolves to bar 4. */
    AmAppleDownbeat downbeats[21];
    for (int i = 0; i <= 20; ++i) downbeats[i] = (AmAppleDownbeat){{i, i * 0.5}, i};
    const AmAppleStableBeatRange stable[] = {{downbeats[0], 20}};
    AmAppleBeatPoint beats[21];
    for (int i = 0; i <= 20; ++i) beats[i] = (AmAppleBeatPoint){i, i * 0.5};
    const AmAppleDownbeat end20[] = {downbeats[20]};
    AmAppleCandidateRange candidates[2];
    count = 0;
    require(am_apple_build_candidate_ranges(end20, 1, 16, downbeats, 21, stable, 1, beats, 21,
                    candidates, 2, &count) == 1 && count == 1
                    && candidates[0].bounds[0].bar_index == 4
                    && candidates[0].bounds[1].bar_index == 20,
            "candidate generation must not cap at 16 bars");

    /* Stable suffix is a hard reject, not a silent fallback. */
    const AmAppleStableBeatRange shortStable[] = {{downbeats[0], 8}};
    count = 0;
    require(am_apple_build_candidate_ranges(end20, 1, 16, downbeats, 21, shortStable, 1, beats, 21,
                    candidates, 2, &count) == 1 && count == 0,
            "stable suffix miss must reject the candidate");
    printf("PASS: native four-bar grid, minimum_bars discard, no 16-bar cap and stable suffix reject\n");
}

static void verify_step_schedule(void) {
    double out[16];
    unsigned long count = 0;
    const double half[] = {0.0, 0.5};
    require(am_apple_generate_boundaries(half, 2, 0.2, out, 16, &count) == AM_APPLE_TIMELINE_OK
                    && count == 3 && fabs(out[0]) < 1e-12 && fabs(out[1] - 0.2) < 1e-12
                    && fabs(out[2] - 0.5) < 1e-12,
            "0.5s anchor gap must become 0.2 + 0.5 and keep the anchor");
    const double short_gap[] = {0.0, 0.35};
    require(am_apple_generate_boundaries(short_gap, 2, 0.2, out, 16, &count) == AM_APPLE_TIMELINE_OK
                    && count == 2 && fabs(out[0]) < 1e-12 && fabs(out[1] - 0.35) < 1e-12,
            "0.35s anchor gap must not be split");
    const double exact[] = {0.0, 0.4};
    require(am_apple_generate_boundaries(exact, 2, 0.2, out, 16, &count) == AM_APPLE_TIMELINE_OK
                    && count == 3 && fabs(out[1] - 0.2) < 1e-12 && fabs(out[2] - 0.4) < 1e-12,
            "0.4s anchor gap must become 0.2 + 0.2");
    const double anchors[] = {0.0, 0.9, 1.5};
    require(am_apple_generate_boundaries(anchors, 3, 0.2, out, 16, &count) == AM_APPLE_TIMELINE_OK
                    && count == 7 && fabs(out[4] - 0.9) < 1e-12
                    && fabs(out[count - 1] - 1.5) < 1e-12,
            "preferred anchors must survive the native 2-step subdivision rule");
    printf("PASS: native stepped boundary subdivision\n");
}

int main(void) {
    verify_pitch_pre_roll();
    verify_smart_reverb();
    verify_smart_reverb_tail();
    verify_style8_score();
    verify_candidate_filters();
    verify_step_schedule();
    if (failures) {
        fprintf(stderr, "%d native host failure(s)\n", failures);
        return 1;
    }
    printf("PASS: native host pre-roll, smart reverb and style8 score\n");
    return 0;
}
