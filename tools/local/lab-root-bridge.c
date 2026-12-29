/* Route explicit su requests out of PRoot. The listener runs as the Lab app,
 * never as root; KernelSU still authorizes each /system/bin/su invocation.
 * No TCP listener, shell interpolation, exported Android component, or grant
 * changes. Private socket + SO_PEERCRED restrict requests to this app UID.
 */
#define _GNU_SOURCE
#include <sys/socket.h>
#include <sys/un.h>
#include <sys/stat.h>
#include <sys/file.h>
#include <sys/wait.h>
#include <sys/prctl.h>
#include <sys/ioctl.h>
#include <termios.h>
#include <poll.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#include <errno.h>

#define BASE "/data/data/io.github.local.termux/files"
#define RUN BASE "/dev/run"
#define SOCK RUN "/su.sock"
#define LIMIT 65536
#define MAXARGS 128
#define MAGIC 0x4c535531u
static volatile sig_atomic_t connection = -1;
static volatile sig_atomic_t resized = 0;
static volatile sig_atomic_t terminal_master = -1;

static int peer_ok(int fd) {
    struct ucred c;
    socklen_t n = sizeof(c);
    return getsockopt(fd, SOL_SOCKET, SO_PEERCRED, &c, &n) == 0 && c.uid == getuid();
}
static int connect_bridge(void) {
    int fd = socket(AF_UNIX, SOCK_SEQPACKET | SOCK_CLOEXEC, 0);
    struct sockaddr_un a = { .sun_family = AF_UNIX };
    strcpy(a.sun_path, SOCK);
    if (fd < 0) return -1;
    if (connect(fd, (struct sockaddr *)&a, sizeof(a)) || !peer_ok(fd)) {
        close(fd); return -1;
    }
    return fd;
}
static void reply(int fd, int status) {
    int32_t code = status;
    (void)send(fd, &code, sizeof(code), MSG_NOSIGNAL);
}
static int traced(void) {
    char line[128];
    FILE *f = fopen("/proc/self/status", "r");
    if (!f) return 1;
    int pid = 0;
    while (fgets(line, sizeof(line), f))
        if (sscanf(line, "TracerPid: %d", &pid) == 1) break;
    fclose(f);
    return pid != 0;
}
static int app_domain(void) {
    char label[256] = {0};
    int fd = open("/proc/self/attr/current", O_RDONLY | O_CLOEXEC);
    if (fd < 0) return 0;
    ssize_t n = read(fd, label, sizeof(label) - 1);
    close(fd);
    return n > 0 && !strncmp(label, "u:r:untrusted_app", strlen("u:r:untrusted_app"));
}
static char *next_string(char **cursor, char *end) {
    char *s = *cursor;
    char *zero = memchr(s, 0, (size_t)(end - s));
    if (!zero) return NULL;
    *cursor = zero + 1;
    return s;
}
static void handle(int fd) {
    char buf[LIMIT];
    union { struct cmsghdr align; char b[CMSG_SPACE(sizeof(int) * 5)]; } control;
    struct iovec io = { .iov_base = buf, .iov_len = sizeof(buf) };
    struct msghdr m = { .msg_iov = &io, .msg_iovlen = 1,
        .msg_control = control.b, .msg_controllen = sizeof(control.b) };
    int fds[5] = {-1, -1, -1, -1, -1}, count = 0;
    struct pollfd p = { .fd = fd, .events = POLLIN };
    if (!peer_ok(fd) || poll(&p, 1, 10000) <= 0) return;
    ssize_t n = recvmsg(fd, &m, MSG_CMSG_CLOEXEC);
    for (struct cmsghdr *c = CMSG_FIRSTHDR(&m); c; c = CMSG_NXTHDR(&m, c)) {
        if (c->cmsg_level != SOL_SOCKET || c->cmsg_type != SCM_RIGHTS) continue;
        size_t nf = (c->cmsg_len - CMSG_LEN(0)) / sizeof(int);
        int *got = (int *)CMSG_DATA(c);
        for (size_t i = 0; i < nf; ++i) {
            if (count < 5) fds[count++] = got[i]; else close(got[i]);
        }
    }
    uint32_t header[2];
    if (n < (ssize_t)sizeof(header) || (m.msg_flags & (MSG_TRUNC | MSG_CTRUNC))) goto bad;
    memcpy(header, buf, sizeof(header));
    if (header[0] != MAGIC) goto bad;
    if (header[1] == UINT32_MAX && count == 0) { reply(fd, 0); return; }
    if (header[1] > MAXARGS || count != 5) goto bad;
    char *cursor = buf + sizeof(header), *end = buf + n;
    char *cwd = next_string(&cursor, end), *term = next_string(&cursor, end);
    if (!cwd || cwd[0] != '/' || !term || strlen(term) > 128) goto bad;
    char *args[MAXARGS + 2] = {"su"};
    for (uint32_t i = 0; i < header[1]; ++i) {
        args[i + 1] = next_string(&cursor, end);
        if (!args[i + 1]) goto bad;
    }
    if (cursor != end) goto bad;
    signal(SIGCHLD, SIG_DFL);
    pid_t pid = fork();
    if (pid < 0) goto bad;
    if (pid == 0) {
        (void)setsid();
        for (int i = 0; i < 3; ++i) {
            if (dup2(fds[i], i) < 0) _exit(126);
        }
        if (ioctl(fds[4], TIOCSCTTY, 0) < 0) {
            perror("su: controlling terminal"); _exit(126);
        }
        /* The directory FD preserves the physical Lab cwd despite PRoot aliases. */
        if (fchdir(fds[3])) { perror("su: working directory"); _exit(126); }
        for (int i = 0; i < 5; ++i) if (fds[i] > 2) close(fds[i]);
        close(fd);
        clearenv();
        setenv("PATH", "/system/bin:/system/xbin", 1);
        setenv("HOME", BASE "/home", 1);
        setenv("TMPDIR", BASE "/usr/tmp", 1);
        setenv("SHELL", "/system/bin/sh", 1);
        setenv("TERM", *term ? term : "xterm-256color", 1);
        setenv("LANG", "en_US.UTF-8", 1);
        signal(SIGPIPE, SIG_DFL);
        execv("/system/bin/su", args);
        perror("su: native KernelSU invocation");
        _exit(127);
    }
    for (int i = 0; i < 5; ++i) close(fds[i]);
    int status;
    for (;;) {
        pid_t done = waitpid(pid, &status, WNOHANG);
        if (done == pid) break;
        if (done < 0 && errno != EINTR) { reply(fd, 126); return; }
        if (poll(&p, 1, 100) > 0) {
            int32_t sig;
            ssize_t got = recv(fd, &sig, sizeof(sig), 0);
            if (got <= 0) {
                /* Best effort: Android su may already have changed UID. */
                (void)kill(-pid, SIGHUP);
                while (waitpid(pid, &status, 0) < 0 && errno == EINTR) {}
                return;
            }
            if (got == sizeof(sig) && (sig == SIGINT || sig == SIGTERM || sig == SIGHUP || sig == SIGQUIT))
                (void)kill(-pid, sig);
        }
    }
    reply(fd, WIFEXITED(status) ? WEXITSTATUS(status) : 128 + WTERMSIG(status));
    return;
bad:
    for (int i = 0; i < count; ++i) close(fds[i]);
    reply(fd, 126);
}
static int ensure_server(void) {
    /* Never start a traced listener: all children would still be in PRoot. */
    struct stat st;
    if (getuid() == 0 || stat(BASE, &st) || st.st_uid != getuid() || traced() || !app_domain()) {
        fputs("lab-su: listener must start in the native Lab app shell\n", stderr); return 1;
    }
    umask(077);
    if (mkdir(RUN, 0700) && errno != EEXIST) return 1;
    int lock = open(RUN "/su.lock", O_CREAT | O_RDWR | O_CLOEXEC | O_NOFOLLOW, 0600);
    if (lock < 0) return 1;
    if (flock(lock, LOCK_EX | LOCK_NB)) {
        close(lock);
        for (int i = 0; i < 100; ++i) {
            int fd = connect_bridge();
            if (fd >= 0) { close(fd); return 0; }
            usleep(10000);
        }
        return 1;
    }
    int ready[2];
    if (pipe2(ready, O_CLOEXEC)) { close(lock); return 1; }
    pid_t pid = fork();
    if (pid < 0) { close(lock); close(ready[0]); close(ready[1]); return 1; }
    if (pid > 0) {
        close(lock); close(ready[1]);
        char ok = 0;
        ssize_t n = read(ready[0], &ok, 1);
        close(ready[0]);
        return n == 1 && ok == '1' ? 0 : 1;
    }
    close(ready[0]);
    setsid();
    prctl(PR_SET_NAME, "lab-su-bridge", 0, 0, 0);
    /* Do not keep the native terminal or its pipe ends open. */
    int null = open("/dev/null", O_RDWR);
    for (int i = 0; i < 3; ++i) dup2(null, i);
    if (null > 2) close(null);
    for (int i = 3; i < 4096; ++i) if (i != lock && i != ready[1]) close(i);
    int listener = socket(AF_UNIX, SOCK_SEQPACKET | SOCK_CLOEXEC, 0);
    struct sockaddr_un a = { .sun_family = AF_UNIX };
    strcpy(a.sun_path, SOCK);
    unlink(SOCK);
    if (listener < 0 || bind(listener, (struct sockaddr *)&a, sizeof(a)) || listen(listener, 16)) _exit(1);
    signal(SIGCHLD, SIG_IGN);
    signal(SIGPIPE, SIG_IGN);
    (void)write(ready[1], "1", 1); close(ready[1]);
    for (;;) {
        int fd = accept4(listener, NULL, NULL, SOCK_CLOEXEC);
        if (fd < 0) { if (errno == EINTR) continue; _exit(1); }
        if (!peer_ok(fd)) { close(fd); continue; }
        pid_t worker = fork();
        if (worker == 0) {
            close(listener); close(lock);
            handle(fd); close(fd); _exit(0);
        }
        close(fd);
    }
}
static void forward_signal(int sig) {
    int saved = errno;
    if (sig == SIGWINCH) { resized = 1; errno = saved; return; }
    if (terminal_master >= 0 && (sig == SIGINT || sig == SIGQUIT)) {
        (void)ioctl(terminal_master, TIOCSIG, sig);
        errno = saved; return;
    }
    int32_t value = sig;
    if (connection >= 0) (void)send(connection, &value, sizeof(value), MSG_NOSIGNAL | MSG_DONTWAIT);
    errno = saved;
}
static int copy_bytes(int fd, const char *buf, ssize_t n) {
    while (n > 0) {
        ssize_t done = write(fd, buf, (size_t)n);
        if (done < 0 && errno == EINTR) continue;
        if (done <= 0) return -1;
        buf += done; n -= done;
    }
    return 0;
}
static int relay_terminal(int fd, int master) {
    struct termios original, raw;
    if (tcgetattr(0, &original)) return 125;
    raw = original;
    cfmakeraw(&raw);
    if (tcsetattr(0, TCSANOW, &raw)) return 125;
    terminal_master = master;
    struct sigaction sa = { .sa_handler = forward_signal };
    sigemptyset(&sa.sa_mask);
    sigaction(SIGWINCH, &sa, NULL);
    resized = 1;
    int32_t code = 125;
    char data[4096];
    struct pollfd p[] = {{fd, POLLIN, 0}, {0, POLLIN, 0}, {master, POLLIN, 0}};
    for (;;) {
        if (resized) {
            struct winsize w;
            if (!ioctl(0, TIOCGWINSZ, &w)) (void)ioctl(master, TIOCSWINSZ, &w);
            resized = 0;
        }
        if (poll(p, 3, -1) < 0) { if (errno == EINTR) continue; break; }
        if (p[2].revents & (POLLIN | POLLHUP)) {
            ssize_t n = read(master, data, sizeof(data));
            if (n > 0) { if (copy_bytes(1, data, n)) break; }
            else if (n == 0 || (n < 0 && errno == EIO)) p[2].fd = -1;
        }
        if (p[1].revents & (POLLIN | POLLHUP)) {
            ssize_t n = read(0, data, sizeof(data));
            if (n > 0) { if (copy_bytes(master, data, n)) break; }
            else if (n == 0) break;
        }
        if (p[0].revents & (POLLIN | POLLHUP | POLLERR)) {
            if (recv(fd, &code, sizeof(code), 0) != sizeof(code)) code = 125;
            /* su can exit just before its final terminal output is consumed. */
            (void)fcntl(master, F_SETFL, O_NONBLOCK);
            ssize_t n;
            while ((n = read(master, data, sizeof(data))) > 0)
                if (copy_bytes(1, data, n)) break;
            break;
        }
    }
    terminal_master = -1;
    (void)tcsetattr(0, TCSANOW, &original);
    return code;
}
static int client(int argc, char **argv, int probe) {
    if (argc > MAXARGS) return 126;
    char buf[LIMIT], cwd[4096];
    uint32_t h[2] = {MAGIC, probe ? UINT32_MAX : (uint32_t)argc};
    memcpy(buf, h, sizeof(h));
    size_t used = sizeof(h);
    if (!probe) {
        if (!getcwd(cwd, sizeof(cwd))) { perror("su: cwd"); return 126; }
        char *term = getenv("TERM");
        for (int i = -2; i < argc; ++i) {
            const char *s = i == -2 ? cwd : (i == -1 ? (term ? term : "") : argv[i]);
            size_t n = strlen(s) + 1;
            if (n > LIMIT - used) return 126;
            memcpy(buf + used, s, n); used += n;
        }
    }
    int fd = connect_bridge();
    if (fd < 0) {
        fputs("lab-su: native helper unavailable; open a new Termux Lab session and retry\n", stderr);
        return 125;
    }
    union { struct cmsghdr align; char b[CMSG_SPACE(sizeof(int) * 5)]; } control = {0};
    struct iovec io = { .iov_base = buf, .iov_len = used };
    struct msghdr m = { .msg_iov = &io, .msg_iovlen = 1 };
    int cwd_fd = -1, master = -1, slave = -1;
    int interactive = isatty(0) && isatty(1) && isatty(2);
    if (!probe) {
        cwd_fd = open(".", O_RDONLY | O_DIRECTORY | O_CLOEXEC);
        if (cwd_fd < 0) { close(fd); return 126; }
        /* A private controlling tty also delivers Ctrl-C to root commands
         * with pipe stdio, without trying to signal another UID directly. */
        {
            char path[128];
            master = posix_openpt(O_RDWR | O_NOCTTY | O_CLOEXEC);
            if (master < 0 || grantpt(master) || unlockpt(master) || ptsname_r(master, path, sizeof(path))) {
                perror("su: create terminal"); return 126;
            }
            slave = open(path, O_RDWR | O_NOCTTY | O_CLOEXEC);
            if (slave < 0) { perror("su: open terminal"); return 126; }
            struct termios t;
            struct winsize w;
            if (!tcgetattr(0, &t)) (void)tcsetattr(slave, TCSANOW, &t);
            if (!ioctl(0, TIOCGWINSZ, &w)) (void)ioctl(slave, TIOCSWINSZ, &w);
        }
        m.msg_control = control.b; m.msg_controllen = sizeof(control.b);
        struct cmsghdr *c = CMSG_FIRSTHDR(&m);
        c->cmsg_level = SOL_SOCKET; c->cmsg_type = SCM_RIGHTS; c->cmsg_len = CMSG_LEN(sizeof(int) * 5);
        int fds[] = {0, 1, 2, cwd_fd, slave};
        if (interactive) fds[0] = fds[1] = fds[2] = slave;
        memcpy(CMSG_DATA(c), fds, sizeof(fds));
    }
    ssize_t sent = sendmsg(fd, &m, MSG_NOSIGNAL);
    if (cwd_fd >= 0) close(cwd_fd);
    if (slave >= 0) close(slave);
    if (sent != (ssize_t)used) { close(fd); return 125; }
    connection = fd;
    struct sigaction sa = { .sa_handler = forward_signal };
    sigemptyset(&sa.sa_mask);
    sigaction(SIGINT, &sa, NULL); sigaction(SIGTERM, &sa, NULL);
    sigaction(SIGHUP, &sa, NULL); sigaction(SIGQUIT, &sa, NULL);
    int32_t code = 125;
    ssize_t n;
    terminal_master = master;
    if (master >= 0 && interactive) {
        code = relay_terminal(fd, master);
        n = sizeof(code);
    } else {
        do { n = recv(fd, &code, sizeof(code), 0); } while (n < 0 && errno == EINTR);
    }
    connection = -1; terminal_master = -1;
    if (master >= 0) close(master);
    close(fd);
    if (n != sizeof(code)) return 125;
    if (probe && code == 0) printf("Lab native su helper: uid=%u, ready\n", getuid());
    return code >= 0 && code <= 255 ? code : 125;
}
int main(int argc, char **argv) {
    if (argc == 2 && !strcmp(argv[1], "--ensure")) return ensure_server();
    if (argc == 2 && !strcmp(argv[1], "--probe")) return client(0, NULL, 1);
    if (argc >= 2 && !strcmp(argv[1], "--client")) return client(argc - 2, argv + 2, 0);
    fputs("usage: lab-root-bridge --ensure | --probe | --client [su arguments]\n", stderr);
    return 2;
}
