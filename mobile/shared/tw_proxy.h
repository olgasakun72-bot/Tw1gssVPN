#ifndef TW_PROXY_H
#define TW_PROXY_H

/* Process-local, foreground-only SOCKS5 CONNECT. No traffic interception. */
/* 0 on success, positive errno-style value on failure. Port must be 1..65535. */
int tw_proxy_start(int port, int tcp_split);
/* Same, but every target is reached through an upstream SOCKS5 relay. */
int tw_proxy_start_ex(int port, int tcp_split, const char *relay_host, int relay_port);
void tw_proxy_stop(void);
int tw_proxy_running(void);
/* Relay byte totals since start: used for the Speed cell, nothing else. */
unsigned long long tw_proxy_bytes_sent(void);
unsigned long long tw_proxy_bytes_received(void);

#endif
