/* Minimal host JNI surface for TahoePcmStreamSmoke. The Android build uses
 * android_jni.c; this shim exposes only the stretcher entry points so the host
 * smoke can load a real native library instead of returning before System.load. */
#include <jni.h>
#include "new_time_pitch_stream.h"

static AmNewTimePitchStream *pcm_stream(JNIEnv *env, jobject state) {
    if (!state) return 0;
    void *address = (*env)->GetDirectBufferAddress(env, state);
    if (!address || (unsigned long long)address % _Alignof(AmNewTimePitchStream) != 0) return 0;
    return address;
}

static short *stream_pcm(JNIEnv *env, jobject pcm, jint offset, jint frames, unsigned int channels) {
    if (!pcm || offset < 0 || frames < 0 || (offset % (jint)sizeof(short)) != 0 ||
        (channels != 1 && channels != 2)) return 0;
    jlong end = (jlong)offset + (jlong)frames * channels * sizeof(short);
    if ((*env)->GetDirectBufferCapacity(env, pcm) < end) return 0;
    char *address = (*env)->GetDirectBufferAddress(env, pcm);
    if (!address || (unsigned long long)address % _Alignof(short) != 0) return 0;
    return (short *)(address + offset);
}

static float *stream_pcm_float(JNIEnv *env, jobject pcm, jint offset, jint frames, unsigned int channels) {
    if (!pcm || offset < 0 || frames < 0 || (offset % (jint)sizeof(float)) != 0 ||
        (channels != 1 && channels != 2)) return 0;
    jlong end = (jlong)offset + (jlong)frames * channels * sizeof(float);
    if ((*env)->GetDirectBufferCapacity(env, pcm) < end) return 0;
    char *address = (*env)->GetDirectBufferAddress(env, pcm);
    if (!address || (unsigned long long)address % _Alignof(float) != 0) return 0;
    return (float *)(address + offset);
}

JNIEXPORT jint JNICALL Java_dev_amautomix_diagnostics_TahoePcmStream_nativeStorageSize(
        JNIEnv *env, jclass clazz) {
    (void)env; (void)clazz;
    return (jint)sizeof(AmNewTimePitchStream);
}

JNIEXPORT jboolean JNICALL Java_dev_amautomix_diagnostics_TahoePcmStream_nativeInit(
        JNIEnv *env, jclass clazz, jobject state, jint window, jint channels) {
    (void)clazz;
    return am_new_time_pitch_stream_init(pcm_stream(env, state), window, channels) ? JNI_TRUE : JNI_FALSE;
}

JNIEXPORT jint JNICALL Java_dev_amautomix_diagnostics_TahoePcmStream_nativeQueue(
        JNIEnv *env, jclass clazz, jobject state, jobject pcm, jint offset, jint frames) {
    (void)clazz;
    AmNewTimePitchStream *stream = pcm_stream(env, state);
    if (!stream) return -1;
    const short *input = stream_pcm(env, pcm, offset, frames, stream->channels);
    return input ? (jint)am_new_time_pitch_stream_queue(stream, input, frames) : -1;
}

JNIEXPORT jint JNICALL Java_dev_amautomix_diagnostics_TahoePcmStream_nativeQueueFloat(
        JNIEnv *env, jclass clazz, jobject state, jobject pcm, jint offset, jint frames) {
    (void)clazz;
    AmNewTimePitchStream *stream = pcm_stream(env, state);
    if (!stream) return -1;
    const float *input = stream_pcm_float(env, pcm, offset, frames, stream->channels);
    return input ? (jint)am_new_time_pitch_stream_queue_float(stream, input, frames) : -1;
}

JNIEXPORT jint JNICALL Java_dev_amautomix_diagnostics_TahoePcmStream_nativeDrainFloat(
        JNIEnv *env, jclass clazz, jobject state, jobject pcm, jint offset, jint frames) {
    (void)clazz;
    AmNewTimePitchStream *stream = pcm_stream(env, state);
    if (!stream) return -1;
    float *output = stream_pcm_float(env, pcm, offset, frames, stream->channels);
    return output ? (jint)am_new_time_pitch_stream_drain_float(stream, output, frames) : -1;
}

JNIEXPORT jint JNICALL Java_dev_amautomix_diagnostics_TahoePcmStream_nativeProcess(
        JNIEnv *env, jclass clazz, jobject state, jdouble rate) {
    (void)clazz;
    AmNewTimePitchStream *stream = pcm_stream(env, state);
    return stream ? (jint)am_new_time_pitch_stream_process(stream, rate) : -1;
}

JNIEXPORT void JNICALL Java_dev_amautomix_diagnostics_TahoePcmStream_nativeFinish(
        JNIEnv *env, jclass clazz, jobject state) {
    (void)clazz;
    AmNewTimePitchStream *stream = pcm_stream(env, state);
    if (stream) am_new_time_pitch_stream_finish(stream);
}

JNIEXPORT jint JNICALL Java_dev_amautomix_diagnostics_TahoePcmStream_nativeDrain(
        JNIEnv *env, jclass clazz, jobject state, jobject pcm, jint offset, jint frames) {
    (void)clazz;
    AmNewTimePitchStream *stream = pcm_stream(env, state);
    if (!stream) return -1;
    short *output = stream_pcm(env, pcm, offset, frames, stream->channels);
    return output ? (jint)am_new_time_pitch_stream_drain(stream, output, frames) : -1;
}
