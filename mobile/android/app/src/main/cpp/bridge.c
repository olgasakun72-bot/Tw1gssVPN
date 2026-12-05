#include <jni.h>
#include "tw_proxy.h"

JNIEXPORT jint JNICALL Java_com_tw1gss_mobile_NativeProxy_start(JNIEnv *env, jclass cls, jint port, jboolean split) {
    (void)env; (void)cls;
    return tw_proxy_start((int)port, split ? 1 : 0);
}
JNIEXPORT void JNICALL Java_com_tw1gss_mobile_NativeProxy_stop(JNIEnv *env, jclass cls) {
    (void)env; (void)cls;
    tw_proxy_stop();
}
JNIEXPORT jboolean JNICALL Java_com_tw1gss_mobile_NativeProxy_isRunning(JNIEnv *env, jclass cls) {
    (void)env; (void)cls;
    return tw_proxy_running() ? JNI_TRUE : JNI_FALSE;
}
