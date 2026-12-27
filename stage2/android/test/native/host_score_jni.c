/* Host JNI surface for the Beat recipe score regression. Only the pure score
 * helpers are exported; the Android build uses android_jni.c. */
#include <jni.h>
#include <math.h>
#include "apple_schedule.h"

JNIEXPORT jdouble JNICALL Java_dev_amautomix_diagnostics_TahoeDuration_styleEightScore(
        JNIEnv *env, jclass clazz, jdouble endpoint, jint tag, jboolean vocals,
        jdouble bar_count, jdouble loudness) {
    (void)env; (void)clazz;
    const AmAppleBarCompatibility bars = {
            .bar_score = (double)bar_count, .has_bar_score = 1,
    };
    return am_apple_style8_score((double)endpoint, (unsigned int)tag,
                                 vocals == JNI_TRUE ? 1 : 0, bars, (double)loudness,
                                 __builtin_isfinite((double)loudness));
}

JNIEXPORT jdouble JNICALL Java_dev_amautomix_diagnostics_TahoeDuration_sampleStyleEightEffect(
        JNIEnv *env, jclass clazz, jint curve, jdouble first, jdouble last,
        jdouble start, jdouble end, jdouble time) {
    (void)env; (void)clazz;
    const unsigned char tags[] = {[AM_APPLE_LINEAR] = 128, [AM_APPLE_EASE_OUT_2] = 65,
                                  [AM_APPLE_EASE_IN_4] = 2, [AM_APPLE_EASE_OUT_HALF] = 64,
                                  [AM_APPLE_EASE_IN_HALF] = 0};
    if (curve < AM_APPLE_LINEAR || curve > AM_APPLE_EASE_IN_HALF || !(start < end)) {
        return __builtin_nan("");
    }
    const AmAppleAutomationRamp ramp = {first, last, start, end, tags[curve]};
    const AmAppleAutomationMath math = {log2, sqrt, pow, exp2};
    return am_apple_automation_ramp_value(&ramp, &math, time);
}

static double host_log(double value) { return log(value); }

JNIEXPORT jint JNICALL Java_dev_amautomix_diagnostics_TahoeDuration_tempoCompatibilityRelationship(
        JNIEnv *env, jclass clazz, jdouble outgoing, jdouble incoming, jint expanded) {
    (void)env; (void)clazz;
    return (jint)am_apple_tempo_relationship(outgoing, 0, incoming, 0, expanded & 1,
                                             host_log);
}

JNIEXPORT jdouble JNICALL Java_dev_amautomix_diagnostics_TahoeDuration_styleNineScore(
        JNIEnv *env, jclass clazz, jdouble endpoint, jint tag, jboolean eligibility,
        jlong matched, jboolean crossing, jboolean vocals, jdouble loudness) {
    (void)env; (void)clazz;
    return am_apple_style9_score((double)endpoint, (unsigned int)tag,
                                 eligibility == JNI_TRUE ? 1 : 0, (long long)matched,
                                 crossing == JNI_TRUE ? 1 : 0, vocals == JNI_TRUE ? 1 : 0,
                                 (double)loudness, __builtin_isfinite((double)loudness));
}

JNIEXPORT jdouble JNICALL Java_dev_amautomix_diagnostics_TahoeDuration_styleTwelveScore(
        JNIEnv *env, jclass clazz, jdouble endpoint, jint beforeTag, jint afterTag,
        jlong matched, jboolean vocals, jdouble loudness) {
    (void)env; (void)clazz;
    return am_apple_style12_score((double)endpoint, (unsigned int)beforeTag,
                                  (unsigned int)afterTag, (long long)matched,
                                  vocals == JNI_TRUE ? 1 : 0, (double)loudness,
                                  __builtin_isfinite((double)loudness));
}

JNIEXPORT jdouble JNICALL Java_dev_amautomix_diagnostics_TahoeDuration_scaledBarRatio(
        JNIEnv *env, jclass clazz, jlong outgoing, jlong incoming, jint multiplier) {
    (void)env; (void)clazz;
    const AmAppleBarCompatibility bars = am_apple_candidate_bars(
            (long long)outgoing, (long long)incoming, (unsigned int)multiplier);
    return bars.has_ratio ? bars.scaled_ratio : 0.0;
}

JNIEXPORT jint JNICALL Java_dev_amautomix_diagnostics_TahoeDuration_pairTempoRelationship(
        JNIEnv *env, jclass clazz, jdouble outgoing, jdouble incoming) {
    (void)env; (void)clazz;
    return (jint)am_apple_tempo_relationship((double)outgoing, 0, (double)incoming, 0, 0, log);
}

static void *candidate_buffer(JNIEnv *env, jobject buffer, jint count, jlong element_size) {
    if (!buffer || count < 0 ||
        (*env)->GetDirectBufferCapacity(env, buffer) < (jlong)count * element_size) return 0;
    return (*env)->GetDirectBufferAddress(env, buffer);
}

JNIEXPORT jint JNICALL Java_dev_amautomix_diagnostics_TahoeDuration_buildCandidates(
        JNIEnv *env, jclass clazz, jint outgoing, jlong first_phrase, double time_limit,
        jlong lookback, jobject downbeats, jint downbeat_count, jobject sections, jint section_count,
        jobject stable, jint stable_count, jobject beats, jint beat_count, jobject scratch, jobject output) {
    (void)clazz;
    const AmAppleDownbeat *grid = candidate_buffer(env, downbeats, downbeat_count, sizeof(*grid));
    const AmAppleDownbeat *boundaries = candidate_buffer(env, sections, section_count, sizeof(*boundaries));
    const AmAppleStableBeatRange *ranges = candidate_buffer(env, stable, stable_count, sizeof(*ranges));
    const AmAppleBeatPoint *points = candidate_buffer(env, beats, beat_count, sizeof(*points));
    const jint capacity = outgoing ? downbeat_count : section_count;
    AmAppleDownbeat *ends = candidate_buffer(env, scratch, capacity, sizeof(*ends));
    AmAppleCandidateRange *candidates = candidate_buffer(env, output, capacity, sizeof(*candidates));
    if (!grid || !boundaries || !ranges || !points || !ends || !candidates || lookback < 0) return -1;
    unsigned long end_count;
    const long long phrase = first_phrase;
    const int selected = outgoing
        ? am_apple_outgoing_end_downbeats(phrase < 0 ? 0 : &phrase, grid, downbeat_count,
                                          time_limit, ends, capacity, &end_count)
        : am_apple_incoming_end_downbeats(boundaries, section_count, time_limit, lookback,
                                          ends, capacity, &end_count);
    unsigned long written;
    if (!selected || !am_apple_build_candidate_ranges(ends, end_count, lookback, grid, downbeat_count,
            ranges, stable_count, points, beat_count, candidates, capacity, &written)) return -1;
    return (jint)written;
}

JNIEXPORT jdouble JNICALL Java_dev_amautomix_diagnostics_TahoeDuration_candidateBpm(
        JNIEnv *env, jclass clazz, jobject input, jint count, jlong anchor) {
    (void)clazz;
    const AmAppleTempoSegment *segments = candidate_buffer(env, input, count, sizeof(*segments));
    if (!segments || anchor < 0) return 0.0;
    const AmAppleCandidateTempo *tempo = am_apple_tempo_at_candidate_start(
        (AmAppleCandidateTempoMap){segments, (unsigned long)count, anchor});
    return tempo ? tempo->value : 0.0;
}

JNIEXPORT jdouble JNICALL Java_dev_amautomix_diagnostics_TahoeDuration_candidateMeanBpm(
        JNIEnv *env, jclass clazz, jobject input, jint count) {
    (void)clazz;
    const AmAppleBeatSpan *spans = candidate_buffer(env, input, count, sizeof(*spans));
    double bpm;
    return spans && am_apple_candidate_mean_bpm(spans, (unsigned long)count, &bpm) ? bpm : 0.0;
}

JNIEXPORT jint JNICALL Java_dev_amautomix_diagnostics_TahoeDuration_scaledBoundary(
        JNIEnv *env, jclass clazz, jint tag, jlong end, jlong span, jobject input, jint count) {
    (void)clazz;
    const long long *ordinals = candidate_buffer(env, input, count, sizeof(*ordinals));
    unsigned long index;
    return ordinals && am_apple_scaled_incoming_boundary(tag, end, span, end, ordinals,
            (unsigned long)count, &index) ? (jint)index : -1;
}

JNIEXPORT jboolean JNICALL Java_dev_amautomix_diagnostics_TahoeDuration_leadingVocals(
        JNIEnv *env, jclass clazz, jobject input, jint count, jdouble end) {
    (void)clazz;
    const AmAppleVocalInterval *intervals = candidate_buffer(env, input, count, sizeof(*intervals));
    return am_apple_significant_leading_vocals(intervals, (unsigned long)(count < 0 ? 0 : count), end)
        ? JNI_TRUE : JNI_FALSE;
}

JNIEXPORT jdouble JNICALL Java_dev_amautomix_diagnostics_TahoeDuration_trailingLoudnessRatio(
        JNIEnv *env, jclass clazz, jobject input, jint count, jboolean has_vocals,
        jdouble start, jdouble end) {
    (void)clazz;
    const AmAppleLoudnessSample *samples = candidate_buffer(env, input, count, sizeof(*samples));
    double ratio;
    return samples && am_apple_trailing_loudness_ratio(samples, (unsigned long)count,
        has_vocals, (AmAppleTimeRange){start, end}, end - start, &ratio) ? ratio : __builtin_nan("");
}

JNIEXPORT jint JNICALL Java_dev_amautomix_diagnostics_TahoeDuration_meanTempoMultiplier(
        JNIEnv *env, jclass clazz, jdouble outgoing, jdouble incoming) {
    (void)env; (void)clazz;
    return (jint)am_apple_nearest_tempo_multiplier((double)outgoing, (double)incoming, log);
}
