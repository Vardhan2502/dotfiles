/* Lightweight inotify watcher for Waybar music buttons (~1 MB RSS, 0 wakeups/s idle). */
#define _POSIX_C_SOURCE 200809L
#include <errno.h>
#include <signal.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/inotify.h>
#include <unistd.h>

static volatile sig_atomic_t running = 1;

static void on_sig(int sig) {
    (void)sig;
    running = 0;
}

static bool has_json_bool_true(const char *buf, const char *key) {
    const char *p = strstr(buf, key);
    if (!p) return false;
    p += strlen(key);
    while (*p == ' ' || *p == '\t' || *p == ':') p++;
    return strncmp(p, "true", 4) == 0;
}

static bool has_json_str_val(const char *buf, const char *key, const char *val) {
    const char *p = strstr(buf, key);
    if (!p) return false;
    p += strlen(key);
    while (*p == ' ' || *p == '\t' || *p == ':') p++;
    if (*p != '"') return false;
    p++;
    size_t n = strlen(val);
    return strncmp(p, val, n) == 0 && p[n] == '"';
}

static void emit_state(const char *state_path, const char *which, char *last, size_t last_sz) {
    const char *out = "";
    bool is_playing = false;
    FILE *fp = fopen(state_path, "r");
    if (fp) {
        char buf[512];
        size_t n = fread(buf, 1, sizeof(buf) - 1, fp);
        fclose(fp);
        buf[n] = '\0';
        is_playing = has_json_bool_true(buf, "\"active\"") &&
                     has_json_str_val(buf, "\"status\"", "Playing");
    }
    if (strcmp(which, "prev") == 0) {
        out = "\xef\x81\x88"; /* \uf048 */
    } else if (strcmp(which, "next") == 0) {
        out = "\xef\x81\x91"; /* \uf051 */
    } else if (strcmp(which, "play") == 0) {
        out = is_playing
                  ? "\xef\x81\x8c" /* \uf04c pause */
                  : "\xef\x81\x8b"; /* \uf04b play */
    }
    if (strcmp(out, last) != 0) {
        snprintf(last, last_sz, "%s", out);
        puts(out);
        fflush(stdout);
    }
}

int main(int argc, char **argv) {
    if (argc < 2) {
        fprintf(stderr, "Usage: musicbtn <prev|play|next>\n");
        return 2;
    }
    const char *which = argv[1];

    struct sigaction sa;
    memset(&sa, 0, sizeof(sa));
    sa.sa_handler = on_sig;
    sigemptyset(&sa.sa_mask);
    sa.sa_flags = 0; /* no SA_RESTART so SIGTERM interrupts blocking read() */
    sigaction(SIGTERM, &sa, NULL);
    sigaction(SIGINT, &sa, NULL);

    const char *rt = getenv("XDG_RUNTIME_DIR");
    char rt_buf[128];
    if (!rt || !rt[0]) {
        snprintf(rt_buf, sizeof(rt_buf), "/run/user/%u", (unsigned)getuid());
        rt = rt_buf;
    }

    char state_path[256];
    snprintf(state_path, sizeof(state_path), "%s/waybar-music.json", rt);

    char last[16] = "\x01";
    emit_state(state_path, which, last, sizeof(last));

    int infd = inotify_init1(IN_CLOEXEC);
    if (infd < 0) return 1;

    uint32_t mask = IN_CLOSE_WRITE | IN_MOVED_TO | IN_CREATE | IN_DELETE;
    int wd = inotify_add_watch(infd, rt, mask);
    if (wd < 0) {
        close(infd);
        return 1;
    }

    char ev_buf[4096] __attribute__((aligned(__alignof__(struct inotify_event))));
    while (running && !ferror(stdout)) {
        ssize_t len = read(infd, ev_buf, sizeof(ev_buf));
        if (len < 0) {
            if (errno == EINTR) continue;
            break;
        }
        bool relevant = false;
        for (char *ptr = ev_buf; ptr < ev_buf + len;) {
            const struct inotify_event *ev = (const struct inotify_event *)ptr;
            if (ev->len > 0 && strcmp(ev->name, "waybar-music.json") == 0) {
                relevant = true;
                break;
            }
            ptr += sizeof(struct inotify_event) + ev->len;
        }
        if (relevant) {
            emit_state(state_path, which, last, sizeof(last));
        }
    }

    close(infd);
    return 0;
}
