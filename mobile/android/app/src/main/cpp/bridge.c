#include <jni.h>
#include "tw_proxy.h"

static const char *chars(JNIEnv *env, jstring text) {
    if (!text) return "";
    const char *raw = (*env)->GetStringUTFChars(env, text, NULL);
    return raw ? raw : "";
}

JNIEXPORT jint JNICALL Java_com_tw1gss_mobile_NativeProxy_start(JNIEnv *env, jclass cls, jint port, jboolean split) {
    (void)env; (void)cls;
    return tw_proxy_start((int)port, split ? 1 : 0);
}

JNIEXPORT jint JNICALL Java_com_tw1gss_mobile_NativeProxy_startWithRelay(
        JNIEnv *env, jclass cls, jint port, jboolean split, jstring relayHost, jint relayPort) {
    (void)cls;
    const char *host = chars(env, relayHost);
    jint result = tw_proxy_start_ex((int)port, split ? 1 : 0, host, (int)relayPort);
    if (relayHost) (*env)->ReleaseStringUTFChars(env, relayHost, host);
    return result;
}

JNIEXPORT void JNICALL Java_com_tw1gss_mobile_NativeProxy_stop(JNIEnv *env, jclass cls) {
    (void)env; (void)cls;
    tw_proxy_stop();
}

JNIEXPORT jboolean JNICALL Java_com_tw1gss_mobile_NativeProxy_isRunning(JNIEnv *env, jclass cls) {
    (void)env; (void)cls;
    return tw_proxy_running() ? JNI_TRUE : JNI_FALSE;
}

JNIEXPORT jlong JNICALL Java_com_tw1gss_mobile_NativeProxy_bytesSent(JNIEnv *env, jclass cls) {
    (void)env; (void)cls;
    return (jlong)tw_proxy_bytes_sent();
}

JNIEXPORT jlong JNICALL Java_com_tw1gss_mobile_NativeProxy_bytesReceived(JNIEnv *env, jclass cls) {
    (void)env; (void)cls;
    return (jlong)tw_proxy_bytes_received();
}
