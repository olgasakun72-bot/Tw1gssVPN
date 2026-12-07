package com.tw1gss.mobile;

public final class NativeProxy {
    static { System.loadLibrary("tw1gss"); }
    private NativeProxy() { }
    public static native int start(int port, boolean split);
    /** Start with an optional upstream SOCKS5 relay ("" and 0 mean direct). */
    public static native int startWithRelay(int port, boolean split, String relayHost, int relayPort);
    public static native void stop();
    public static native boolean isRunning();
    public static native long bytesSent();
    public static native long bytesReceived();
}
