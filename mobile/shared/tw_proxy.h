#ifndef TW_PROXY_H
#define TW_PROXY_H

/* Process-local, foreground-only SOCKS5 CONNECT. No traffic interception. */
/* 0 on success, positive errno-style value on failure. Port must be 1..65535. */
int tw_proxy_start(int port, int tcp_split);
void tw_proxy_stop(void);
int tw_proxy_running(void);

#endif
