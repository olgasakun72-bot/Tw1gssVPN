#ifdef __APPLE__
#define _DARWIN_C_SOURCE
#endif
#define _POSIX_C_SOURCE 200112L
#include "tw_proxy.h"
#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <netdb.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <poll.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <time.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <unistd.h>

#define TW_MAX_CLIENTS 64
#define TW_IO_TIMEOUT 10
#define TW_CONNECT_MS 6000
#define TW_CONNECT_ATTEMPTS 2
#define TW_SOCKET_BUFFER 262144
#ifndef MSG_NOSIGNAL
#define MSG_NOSIGNAL 0
#endif

typedef struct Client {
    int local, remote, split;
    struct Client *next;
} Client;

typedef struct Upstream {
    char host[256];
    int port;
} Upstream;

static Upstream upstream_snapshot(void);

static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t clients_drained = PTHREAD_COND_INITIALIZER;
static int running = 0, split_profile = 0, listener = -1, client_count = 0;
/* Optional upstream relay: when set, every target is reached through it. */
static char upstream_host[256] = "";
static int upstream_port = 0;
/* Traffic counters only: no destinations and no content are recorded. */
static unsigned long long bytes_local = 0, bytes_remote = 0;
static pthread_t accept_thread;
static Client *clients = NULL;

static int is_running(void) {
    int state;
    pthread_mutex_lock(&lock); state = running; pthread_mutex_unlock(&lock);
    return state;
}

static void socket_options(int fd) {
    struct timeval timeout = {TW_IO_TIMEOUT, 0};
    setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &timeout, sizeof(timeout));
    setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &timeout, sizeof(timeout));
    /* Fat TCP windows keep high-latency relay links fast. */
    int buffer = TW_SOCKET_BUFFER;
    setsockopt(fd, SOL_SOCKET, SO_RCVBUF, &buffer, sizeof(buffer));
    setsockopt(fd, SOL_SOCKET, SO_SNDBUF, &buffer, sizeof(buffer));
    int on = 1;
    setsockopt(fd, SOL_SOCKET, SO_KEEPALIVE, &on, sizeof(on));
#ifdef TCP_KEEPIDLE
    int idle = 30, interval = 10, count = 3;
    setsockopt(fd, IPPROTO_TCP, TCP_KEEPIDLE, &idle, sizeof(idle));
    setsockopt(fd, IPPROTO_TCP, TCP_KEEPINTVL, &interval, sizeof(interval));
    setsockopt(fd, IPPROTO_TCP, TCP_KEEPCNT, &count, sizeof(count));
#endif
#ifdef SO_NOSIGPIPE
    setsockopt(fd, SOL_SOCKET, SO_NOSIGPIPE, &on, sizeof(on));
#endif
}

static int receive_exact(int fd, void *buffer, size_t length) {
    unsigned char *out = buffer;
    while (length) {
        ssize_t n = recv(fd, out, length, 0);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) return -1;
        out += n; length -= (size_t)n;
    }
    return 0;
}

static int send_all(int fd, const void *buffer, size_t length) {
    const unsigned char *data = buffer;
    while (length) {
        ssize_t n = send(fd, data, length, MSG_NOSIGNAL);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) return -1;
        data += n; length -= (size_t)n;
    }
    return 0;
}

static void reply(int fd, unsigned char code) {
    unsigned char data[10] = {5, code, 0, 1, 0, 0, 0, 0, 0, 0};
    (void)send_all(fd, data, sizeof(data));
}

static int connect_target(Client *client, const char *host, int port) {
    struct addrinfo hints, *results = NULL, *ai;
    char service[6];
    int fd = -1;
    memset(&hints, 0, sizeof(hints));
    hints.ai_socktype = SOCK_STREAM;
    hints.ai_family = AF_UNSPEC;
    /* port is validated before this call. */
    snprintf(service, sizeof(service), "%d", port);
    if (getaddrinfo(host, service, &hints, &results) != 0) return -1;
    for (ai = results; ai && is_running(); ai = ai->ai_next) {
        fd = socket(ai->ai_family, ai->ai_socktype, ai->ai_protocol);
        if (fd < 0) continue;
        socket_options(fd);
        int one = 1;
        setsockopt(fd, IPPROTO_TCP, TCP_NODELAY, &one, sizeof(one));
        int flags = fcntl(fd, F_GETFL, 0);
        if (flags < 0 || fcntl(fd, F_SETFL, flags | O_NONBLOCK) < 0) { close(fd); fd = -1; continue; }
        pthread_mutex_lock(&lock);
        if (!running) { pthread_mutex_unlock(&lock); close(fd); fd = -1; break; }
        client->remote = fd;
        pthread_mutex_unlock(&lock);
        int rc = connect(fd, ai->ai_addr, ai->ai_addrlen);
        if (rc < 0 && errno == EINPROGRESS) {
            struct pollfd p = {fd, POLLOUT, 0};
            int waited = 0;
            rc = -1;
            while (is_running() && waited < TW_CONNECT_MS) {
                int n = poll(&p, 1, 200); waited += 200;
                if (n < 0 && errno == EINTR) continue;
                if (n < 0) break;
                if (n > 0) {
                    int error = 0; socklen_t len = sizeof(error);
                    if (getsockopt(fd, SOL_SOCKET, SO_ERROR, &error, &len) == 0 && !error) rc = 0;
                    break;
                }
            }
        }
        if (rc == 0 && is_running() && fcntl(fd, F_SETFL, flags) == 0) break;
        pthread_mutex_lock(&lock); client->remote = -1; pthread_mutex_unlock(&lock);
        close(fd); fd = -1;
    }
    freeaddrinfo(results);
    return fd;
}

static Upstream upstream_snapshot(void) {
    Upstream copy;
    pthread_mutex_lock(&lock);
    memcpy(copy.host, upstream_host, sizeof(copy.host));
    copy.port = upstream_port;
    pthread_mutex_unlock(&lock);
    return copy;
}

/* Open a TCP connection to one host:port, honouring the stop flag. */
static int tcp_connect(const char *host, int port) {
    struct addrinfo hints, *results = NULL, *ai;
    char service[6];
    int fd = -1;
    memset(&hints, 0, sizeof(hints));
    hints.ai_socktype = SOCK_STREAM;
    hints.ai_family = AF_UNSPEC;
    snprintf(service, sizeof(service), "%d", port);
    if (getaddrinfo(host, service, &hints, &results) != 0) return -1;
    for (ai = results; ai && is_running(); ai = ai->ai_next) {
        fd = socket(ai->ai_family, ai->ai_socktype, ai->ai_protocol);
        if (fd < 0) continue;
        socket_options(fd);
        int one = 1;
        setsockopt(fd, IPPROTO_TCP, TCP_NODELAY, &one, sizeof(one));
        int flags = fcntl(fd, F_GETFL, 0);
        if (flags < 0 || fcntl(fd, F_SETFL, flags | O_NONBLOCK) < 0) { close(fd); fd = -1; continue; }
        int rc = connect(fd, ai->ai_addr, ai->ai_addrlen);
        if (rc < 0 && errno == EINPROGRESS) {
            struct pollfd p = {fd, POLLOUT, 0};
            int waited = 0;
            rc = -1;
            while (is_running() && waited < TW_CONNECT_MS) {
                int n = poll(&p, 1, 200); waited += 200;
                if (n < 0 && errno == EINTR) continue;
                if (n < 0) break;
                if (n > 0) {
                    int error = 0; socklen_t len = sizeof(error);
                    if (getsockopt(fd, SOL_SOCKET, SO_ERROR, &error, &len) == 0 && !error) rc = 0;
                    break;
                }
            }
        }
        if (rc == 0 && is_running() && fcntl(fd, F_SETFL, flags) == 0) break;
        close(fd); fd = -1;
    }
    freeaddrinfo(results);
    return fd;
}

/* Ask an upstream SOCKS5 relay to reach host:port (no authentication). */
static int try_open_via_upstream(const char *host, int port, Upstream upstream) {
    int fd = tcp_connect(upstream.host, upstream.port);
    if (fd < 0) return -1;
    unsigned char greeting[3] = {5, 1, 0};
    unsigned char answer[2];
    if (send_all(fd, greeting, sizeof(greeting)) || receive_exact(fd, answer, 2) ||
        answer[0] != 5 || answer[1] != 0) { close(fd); return -1; }
    unsigned char request[262];
    size_t length = 0;
    request[length++] = 5;      /* version */
    request[length++] = 1;      /* CONNECT */
    request[length++] = 0;      /* reserved */
    unsigned char ip[16];
    size_t host_length = strlen(host);
    if (inet_pton(AF_INET, host, ip) == 1) {
        request[length++] = 1;
        memcpy(request + length, ip, 4); length += 4;
    } else if (inet_pton(AF_INET6, host, ip) == 1) {
        request[length++] = 4;
        memcpy(request + length, ip, 16); length += 16;
    } else {
        if (!host_length || host_length > 255) { close(fd); return -1; }
        request[length++] = 3;
        request[length++] = (unsigned char)host_length;
        memcpy(request + length, host, host_length); length += host_length;
    }
    request[length++] = (unsigned char)(port >> 8);
    request[length++] = (unsigned char)(port & 0xFF);
    if (send_all(fd, request, length)) { close(fd); return -1; }
    unsigned char head[4];
    if (receive_exact(fd, head, 4) || head[0] != 5 || head[1] != 0) { close(fd); return -1; }
    size_t skip = 0;
    if (head[3] == 1) skip = 4 + 2;
    else if (head[3] == 4) skip = 16 + 2;
    else if (head[3] == 3) {
        unsigned char n;
        if (receive_exact(fd, &n, 1)) { close(fd); return -1; }
        skip = (size_t)n + 2;
    } else { close(fd); return -1; }
    unsigned char discard[262];
    if (skip && receive_exact(fd, discard, skip)) { close(fd); return -1; }
    return fd;
}

/* One quick retry: a flaky first handshake must not fail the whole request. */
static int open_via_upstream(const char *host, int port, Upstream upstream) {
    int fd = -1;
    for (int attempt = 0; attempt < TW_CONNECT_ATTEMPTS && fd < 0 && is_running(); ++attempt) {
        fd = try_open_via_upstream(host, port, upstream);
    }
    return fd;
}

static int handshake(Client *client) {
    unsigned char h[4], methods[255], portbytes[2];
    char host[256];
    if (receive_exact(client->local, h, 2) || h[0] != 5 || !h[1]) return -1;
    if (receive_exact(client->local, methods, h[1])) return -1;
    int noauth = 0;
    for (int i = 0; i < h[1]; ++i) if (!methods[i]) noauth = 1;
    unsigned char greeting[2] = {5, noauth ? 0 : 255};
    if (send_all(client->local, greeting, 2) || !noauth) return -1;
    if (receive_exact(client->local, h, 4) || h[0] != 5 || h[2]) { reply(client->local, 1); return -1; }
    if (h[1] != 1) { reply(client->local, 7); return -1; }
    if (h[3] == 1 || h[3] == 4) {
        unsigned char ip[16];
        size_t n = h[3] == 1 ? 4 : 16;
        int family = h[3] == 1 ? AF_INET : AF_INET6;
        if (receive_exact(client->local, ip, n) || !inet_ntop(family, ip, host, sizeof(host))) return -1;
    } else if (h[3] == 3) {
        unsigned char n;
        if (receive_exact(client->local, &n, 1) || !n || receive_exact(client->local, host, n)) return -1;
        for (int i = 0; i < n; ++i) if ((unsigned char)host[i] <= 32 || (unsigned char)host[i] >= 127) { reply(client->local, 8); return -1; }
        host[n] = 0;
    } else { reply(client->local, 8); return -1; }
    if (receive_exact(client->local, portbytes, 2)) return -1;
    int port = ((int)portbytes[0] << 8) | portbytes[1];
    if (!port) { reply(client->local, 1); return -1; }
    Upstream upstream = upstream_snapshot();
    int remote = upstream.port > 0
        ? open_via_upstream(host, port, upstream)
        : connect_target(client, host, port);
    if (remote < 0) { reply(client->local, 4); return -1; }
    pthread_mutex_lock(&lock); client->remote = remote; pthread_mutex_unlock(&lock);
    reply(client->local, 0);
    return 0;
}

static void relay(Client *client) {
    struct pollfd fds[2] = {{client->local, POLLIN, 0}, {client->remote, POLLIN, 0}};
    int first = 1, open_read[2] = {1, 1};
    unsigned char data[16384];
    while (is_running() && (open_read[0] || open_read[1])) {
        int n = poll(fds, 2, 1000);
        if (n < 0 && errno == EINTR) continue;
        if (n < 0) return;
        if (!n) continue;
        for (int i = 0; i < 2; ++i) {
            if (!open_read[i] || !(fds[i].revents & (POLLIN | POLLHUP | POLLERR | POLLNVAL))) continue;
            ssize_t got = recv(fds[i].fd, data, sizeof(data), 0);
            if (got < 0 && errno == EINTR) continue;
            if (got <= 0) { open_read[i] = 0; fds[i].fd = -1; shutdown(i ? client->local : client->remote, SHUT_WR); continue; }
            int destination = i ? client->local : client->remote;
            if (i == 0) {
                pthread_mutex_lock(&lock);
                bytes_local += (unsigned long long)got;
                pthread_mutex_unlock(&lock);
            } else {
                pthread_mutex_lock(&lock);
                bytes_remote += (unsigned long long)got;
                pthread_mutex_unlock(&lock);
            }
            if (i == 0 && first && client->split && got > 1) {
                if (send_all(destination, data, 1)) return;
                struct timespec pause = {0, 10000000}; nanosleep(&pause, NULL);
                if (send_all(destination, data + 1, (size_t)got - 1)) return;
            } else if (send_all(destination, data, (size_t)got)) return;
            if (i == 0) first = 0;
        }
    }
}

static void *serve_client(void *arg) {
    Client *client = arg;
    socket_options(client->local);
    if (handshake(client) == 0) relay(client);
    pthread_mutex_lock(&lock);
    Client **p = &clients;
    while (*p && *p != client) p = &(*p)->next;
    if (*p) *p = client->next;
    int local = client->local, remote = client->remote;
    client_count--;
    pthread_cond_broadcast(&clients_drained);
    pthread_mutex_unlock(&lock);
    if (remote >= 0) close(remote);
    close(local);
    free(client);
    return NULL;
}

static void *accept_loop(void *unused) {
    (void)unused;
    while (is_running()) {
        struct pollfd p = {listener, POLLIN, 0};
        int n = poll(&p, 1, 200);
        if (n <= 0) continue;
        struct sockaddr_in addr; socklen_t len = sizeof(addr);
        int fd = accept(listener, (struct sockaddr *)&addr, &len);
        if (fd < 0) continue;
        Client *client = calloc(1, sizeof(*client));
        if (!client) { close(fd); continue; }
        client->local = fd; client->remote = -1;
        pthread_mutex_lock(&lock);
        if (!running || client_count >= TW_MAX_CLIENTS) { pthread_mutex_unlock(&lock); close(fd); free(client); continue; }
        client->split = split_profile; /* profile snapshot; never modified while running */
        client->next = clients; clients = client; client_count++;
        pthread_t thread;
        if (pthread_create(&thread, NULL, serve_client, client) != 0) {
            clients = client->next; client_count--; pthread_mutex_unlock(&lock); close(fd); free(client); continue;
        }
        pthread_detach(thread);
        pthread_mutex_unlock(&lock);
    }
    return NULL;
}

int tw_proxy_start_ex(int port, int tcp_split, const char *relay_host, int relay_port) {
    int result = tw_proxy_start(port, tcp_split);
    if (result != 0) return result;
    pthread_mutex_lock(&lock);
    if (relay_host && relay_host[0] && strlen(relay_host) < sizeof(upstream_host) &&
        relay_port >= 1 && relay_port <= 65535) {
        strncpy(upstream_host, relay_host, sizeof(upstream_host) - 1);
        upstream_host[sizeof(upstream_host) - 1] = 0;
        upstream_port = relay_port;
    } else {
        upstream_host[0] = 0;
        upstream_port = 0;
    }
    pthread_mutex_unlock(&lock);
    return 0;
}

int tw_proxy_start(int port, int tcp_split) {
    if (port < 1 || port > 65535 || (tcp_split != 0 && tcp_split != 1)) return EINVAL;
    pthread_mutex_lock(&lock);
    if (running || listener >= 0 || client_count) { pthread_mutex_unlock(&lock); return EBUSY; }
    int fd = socket(AF_INET, SOCK_STREAM, 0);
    if (fd < 0) { int err = errno; pthread_mutex_unlock(&lock); return err; }
    int one = 1;
    setsockopt(fd, SOL_SOCKET, SO_REUSEADDR, &one, sizeof(one));
    struct sockaddr_in addr;
    memset(&addr, 0, sizeof(addr));
    addr.sin_family = AF_INET;
    inet_pton(AF_INET, "127.0.0.1", &addr.sin_addr);
    addr.sin_port = htons((uint16_t)port);
    if (bind(fd, (struct sockaddr *)&addr, sizeof(addr)) || listen(fd, 32)) {
        int err = errno; close(fd); pthread_mutex_unlock(&lock); return err;
    }
    listener = fd; split_profile = tcp_split; running = 1;
    bytes_local = 0; bytes_remote = 0;
    int err = pthread_create(&accept_thread, NULL, accept_loop, NULL);
    if (err) { running = 0; listener = -1; close(fd); pthread_mutex_unlock(&lock); return err; }
    pthread_mutex_unlock(&lock);
    return 0;
}

void tw_proxy_stop(void) {
    pthread_mutex_lock(&lock);
    if (!running) { pthread_mutex_unlock(&lock); return; }
    running = 0;
    for (Client *p = clients; p; p = p->next) {
        shutdown(p->local, SHUT_RDWR);
        if (p->remote >= 0) shutdown(p->remote, SHUT_RDWR);
    }
    int fd = listener;
    pthread_t thread = accept_thread;
    pthread_mutex_unlock(&lock);
    pthread_join(thread, NULL);
    pthread_mutex_lock(&lock);
    struct timespec deadline;
    clock_gettime(CLOCK_REALTIME, &deadline);
    deadline.tv_sec += 1;
    while (client_count && pthread_cond_timedwait(&clients_drained, &lock, &deadline) == 0) { }
    listener = -1;
    bytes_local = 0; bytes_remote = 0;
    upstream_host[0] = 0; upstream_port = 0;
    close(fd);
    pthread_mutex_unlock(&lock);
}

int tw_proxy_running(void) { return is_running(); }

unsigned long long tw_proxy_bytes_sent(void) {
    unsigned long long value;
    pthread_mutex_lock(&lock); value = bytes_local; pthread_mutex_unlock(&lock);
    return value;
}

unsigned long long tw_proxy_bytes_received(void) {
    unsigned long long value;
    pthread_mutex_lock(&lock); value = bytes_remote; pthread_mutex_unlock(&lock);
    return value;
}
