package com.tw1gss.mobile;

public final class NativeProxy {
    static { System.loadLibrary("tw1gss"); }
    private NativeProxy() { }
    public static native int start(int port, boolean split);
    public static native void stop();
    public static native boolean isRunning();
}
