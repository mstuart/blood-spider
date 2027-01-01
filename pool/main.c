// Private one-origin GET transport. Blood owns crawl policy.
#ifdef __linux__
#ifndef _GNU_SOURCE
#define _GNU_SOURCE
#endif
#include <fcntl.h>
#include <sys/mman.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <unistd.h>
#endif
#include <curl/curl.h>
#include <signal.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>

enum { MAX_BATCH = 16, MAX_REFILL = 64, MAX_URL = 8192, MAX_VALUE = 8192 };
enum { SLOT_BYTES = 2097152, STORE_BYTES = MAX_BATCH * SLOT_BYTES, EXTERNAL = 65536 };

// The descriptor name advertises which shared requests the helper accepts.
// Leave fd 3 untouched if inherited. A failed setup keeps all replies inline.
static char *body_store(bool *rolling) {
    *rolling = false;
#if defined(__linux__) && defined(MFD_ALLOW_SEALING) && defined(F_SEAL_FUTURE_WRITE)
    const char *enabled = getenv("SPIDER_POOL_MEMFD");
    if (!enabled || (strcmp(enabled, "1") && strcmp(enabled, "2"))) return NULL;
    bool v2 = !strcmp(enabled, "2");
    // Extending a file beyond this limit raises SIGXFSZ before ftruncate
    // can report its failure. Fall back without changing signal handling.
    struct rlimit limit;
    if (getrlimit(RLIMIT_FSIZE, &limit) || limit.rlim_cur < STORE_BYTES) return NULL;
    int fd = memfd_create(v2 ? "spider-bsm2" : "spider-bsm1", MFD_CLOEXEC | MFD_ALLOW_SEALING);
    if (fd < 0) return NULL;
    if (fd == 3 && !fchmod(fd, 0400) && !ftruncate(fd, STORE_BYTES)) {
        void *map = mmap(NULL, STORE_BYTES, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
        if (map != MAP_FAILED) {
            int seals = F_SEAL_GROW | F_SEAL_SHRINK | F_SEAL_FUTURE_WRITE | F_SEAL_SEAL;
            if (fcntl(fd, F_ADD_SEALS, seals) == 0) {
                *rolling = v2;
                return map;
            }
            munmap(map, STORE_BYTES);
        }
    }
    close(fd);
#endif
    return NULL;
}

enum { OK, TRANSIENT, TIMEOUT, TOO_LARGE, TRANSPORT, CONTENT };
static const char *const names[] = {
    "Content-Type", "Location", "Retry-After", "Content-Encoding"
};
#define FIELDS (sizeof(names) / sizeof(names[0]))

typedef struct {
    CURLM *multi;
    struct curl_slist *headers;
    char *host, *port;
    const char *ca;
    long version;
    size_t remaining;
} Pool;

typedef struct {
    CURLU *url;
    CURL *easy;
    bool added, headers_complete, mapped, done, window_limit;
    unsigned seen;
    uint32_t code, status, lengths[FIELDS];
    char values[FIELDS][MAX_VALUE];
    size_t limit, used, capacity;
    size_t *remaining;
    char *body;
} Slot;

// Only EOF between batches is clean. Never allocate from a wire length.
static int line(char *buf, size_t limit) {
    size_t n = 0;
    for (;;) {
        int c = fgetc(stdin);
        if (c == EOF) return n || ferror(stdin) ? -1 : 0;
        if (c == '\n') {
            buf[n] = '\0';
            return n ? 1 : -1;
        }
        if (n == limit || c < 32 || c > 126) return -1;
        buf[n++] = (char)c;
    }
}

static bool batch_header(char *s, long *count, long *timeout, long *limit, long *jobs,
                         bool *shared, bool *early) {
    bool refill = !strncmp(s, "BSR1 ", 5);
    bool bsm2 = !strncmp(s, "BSM2 ", 5);
    bool incremental = bsm2 || !strncmp(s, "BSI1 ", 5);
    *shared = bsm2 || !strncmp(s, "BSM1 ", 5);
    *early = incremental || refill;
    bool window = *early || *shared || !strncmp(s, "BSW1 ", 5);
    if (!window && strncmp(s, "BSP1 ", 5)) return false;
    s += 5;
    long *fields[] = {count, timeout, limit, jobs};
    int n = window ? 4 : 3;
    for (int i = 0; i < n; ++i) {
        if (*s < '1' || *s > '9') return false;
        *fields[i] = strtol(s, &s, 10);
        if (*s++ != (i == n - 1 ? '\0' : ' ')) return false;
    }
    if (!window) *jobs = *count;
    bool valid_count = refill ? *count > MAX_BATCH && *count <= MAX_REFILL : *count <= MAX_BATCH;
    if (incremental && (*count < 2 || *jobs > *count)) return false;
    return valid_count && *timeout <= 120000 && *jobs <= MAX_BATCH &&
           ((!window && *limit == 524288) || *limit == 2097152);
}

// Use the very same URL object for validation and transfer. Reject ambiguous
// authorities, including scoped IPv6 addresses and encoded host characters.
static bool same_origin(Pool *p, CURLU *url, const char *raw) {
    if (strncmp(raw, "https://", 8) || strpbrk(raw, " #\\")) return false;
    const char *authority = raw + 8;
    size_t end = strcspn(authority, "/?%@");
    if (!end || authority[end] != '/' || authority[end - 1] == ':') return false;
    if (curl_url_set(url, CURLUPART_URL, raw, CURLU_DISALLOW_USER)) return false;

    char *host = NULL, *port = NULL;
    bool valid = !curl_url_get(url, CURLUPART_HOST, &host, 0) &&
                 !curl_url_get(url, CURLUPART_PORT, &port, CURLU_DEFAULT_PORT) &&
                 *host && strcmp(port, "0");
    if (valid && !p->host) {
        p->host = host;
        p->port = port;
        return true;
    }
    bool match = valid && !strcasecmp(host, p->host) && !strcmp(port, p->port);
    curl_free(host);
    curl_free(port);
    return match;
}

static size_t body(char *data, size_t size, size_t n, void *ctx) {
    Slot *s = ctx;
    if (size != 1 || n > s->limit - s->used) {
        s->code = TOO_LARGE;
        return 0;
    }
    if (!n) return 0;
    if (s->remaining) {
        if (n > *s->remaining) {
            s->window_limit = true;
            s->code = TOO_LARGE;
            return 0;
        }
        // Charge the entire window, even after earlier frames were flushed.
        // Only pipe replies need growable buffers. Never realloc a mapped slot.
        if (!s->mapped && s->used + n > s->capacity) {
            size_t capacity = (s->used + n + 16383) & ~(size_t)16383;
            char *more = realloc(s->body, capacity);
            if (!more) {
                s->code = TRANSPORT;
                return 0;
            }
            s->body = more;
            s->capacity = capacity;
        }
        *s->remaining -= n;
    }
    memcpy(s->body + s->used, data, n);
    s->used += n;
    return n;
}

static bool ows(char c) {
    return c == ' ' || c == '\t';
}

static size_t header(char *data, size_t size, size_t n, void *ctx) {
    Slot *s = ctx;
    if (size != 1 || !n) return 0;
    if (n >= 5 && !memcmp(data, "HTTP/", 5)) {
        // Drop interim responses such as 103 Early Hints.
        s->seen = 0;
        s->headers_complete = false;
        memset(s->lengths, 0, sizeof(s->lengths));
        return n;
    }
    if (*data == '\r' || *data == '\n') {
        s->headers_complete = true;
        return n;
    }
    if (ows(*data)) goto invalid;
    for (size_t i = 0; i < FIELDS; i++) {
        size_t k = strlen(names[i]);
        if (n <= k || strncasecmp(data, names[i], k)) continue;
        if (ows(data[k])) goto invalid;
        if (data[k] != ':') continue;
        if (s->headers_complete || (s->seen & (1u << i))) goto invalid;
        s->seen |= 1u << i;
        size_t end = n;
        if (end && data[end - 1] == '\n') end--;
        if (end && data[end - 1] == '\r') end--;
        k++;
        while (k < end && ows(data[k])) k++;
        while (end > k && ows(data[end - 1])) end--;
        if (end - k > MAX_VALUE) goto invalid;
        for (size_t j = k; j < end; j++) {
            unsigned char c = data[j];
            if ((c < 32 && c != '\t') || c == 127) goto invalid;
        }
        memcpy(s->values[i], data + k, end - k);
        s->lengths[i] = (uint32_t)(end - k);
        break;
    }
    return n;
invalid:
    s->code = CONTENT;
    return 0;
}

// Each slot owns its URL and callback storage for the life of the worker.
static bool configure(Pool *p, Slot *s) {
    s->easy = curl_easy_init();
    if (!s->easy) return false;
#define SET(option, value) do { if (curl_easy_setopt(s->easy, option, value)) return false; } while (0)
    SET(CURLOPT_CURLU, s->url);
    SET(CURLOPT_PROTOCOLS_STR, "https");
    SET(CURLOPT_FOLLOWLOCATION, 0L);
    SET(CURLOPT_SUPPRESS_CONNECT_HEADERS, 1L);
    SET(CURLOPT_SSL_VERIFYPEER, 1L);
    SET(CURLOPT_SSL_VERIFYHOST, 2L);
    if (p->ca) SET(CURLOPT_CAINFO, p->ca);
    SET(CURLOPT_HTTP_VERSION, p->version);
    SET(CURLOPT_NOSIGNAL, 1L);
    // Wait for ALPN before opening competing connections to a cold origin.
    if (p->version == CURL_HTTP_VERSION_2TLS) SET(CURLOPT_PIPEWAIT, 1L);
    SET(CURLOPT_USERAGENT, "BloodSpider/0.63.0");
    SET(CURLOPT_HTTPHEADER, p->headers);
    SET(CURLOPT_HTTP_CONTENT_DECODING, 0L);
    SET(CURLOPT_WRITEFUNCTION, body);
    SET(CURLOPT_WRITEDATA, s);
    SET(CURLOPT_HEADERFUNCTION, header);
    SET(CURLOPT_HEADERDATA, s);
#undef SET
    return true;
}

static bool prepare(Pool *p, Slot *s, const char *raw, long timeout, long limit,
                    char *store, size_t *remaining) {
    s->code = s->status = s->seen = 0;
    s->used = s->capacity = 0;
    s->remaining = remaining;
    s->done = s->headers_complete = s->window_limit = false;
    memset(s->lengths, 0, sizeof(s->lengths));
    if (!s->url) s->url = curl_url();
    if (!s->url) return false;
    if (!same_origin(p, s->url, raw)) {
        s->code = TRANSPORT;
        return true;
    }
    if (!s->easy && !configure(p, s)) return false;
    if (curl_easy_setopt(s->easy, CURLOPT_TIMEOUT_MS, timeout) ||
        curl_easy_setopt(s->easy, CURLOPT_MAXFILESIZE_LARGE, (curl_off_t)limit)) return false;
    s->limit = (size_t)limit;
    s->mapped = store != NULL;
    if (remaining && !store) return true;
    s->body = store ? store : malloc(s->limit);
    return s->body != NULL;
}

static void release_body(Slot *s) {
    if (!s->mapped) free(s->body);
    s->body = NULL;
    s->mapped = false;
}

static bool retryable(long status) {
    return status == 408 || status == 429 || status == 500 ||
           status == 502 || status == 503 || status == 504;
}

static uint32_t result(Slot *s, CURLcode code) {
    if (s->code) return s->code;
    long status = 0;
    switch (code) {
        case CURLE_OK:
            if (curl_easy_getinfo(s->easy, CURLINFO_RESPONSE_CODE, &status) ||
                status < 200 || status > 599) return TRANSPORT;
            s->status = (uint32_t)status;
            return OK;
        case CURLE_COULDNT_RESOLVE_HOST:
        case CURLE_COULDNT_CONNECT:
        case CURLE_GOT_NOTHING:
        case CURLE_SEND_ERROR:
            return TRANSIENT;
        case CURLE_PARTIAL_FILE:
        case CURLE_RECV_ERROR:
        case CURLE_HTTP2_STREAM:
        case CURLE_OPERATION_TIMEDOUT:
            // A body failure cannot cancel a backoff in complete headers.
            // Forward only the status and hint, never partial or coded bytes.
            if (s->headers_complete && s->lengths[2] &&
                !curl_easy_getinfo(s->easy, CURLINFO_RESPONSE_CODE, &status) && retryable(status)) {
                s->status = (uint32_t)status;
                s->lengths[0] = s->lengths[1] = s->lengths[3] = 0;
                s->used = 0;
                return OK;
            }
            return code == CURLE_OPERATION_TIMEDOUT ? TIMEOUT : TRANSIENT;
        case CURLE_FILESIZE_EXCEEDED: return TOO_LARGE;
        default: return TRANSPORT;
    }
}

// Check headers even if the response body is still arriving. Spider handles
// retry policy, but a queued URL must not start after a server backoff.
static const Slot *refill_blocker(Slot *slots, long started) {
    for (long i = 0; i < started; i++) {
        Slot *s = &slots[i];
        if (s->remaining && (s->code == CONTENT || s->code == TOO_LARGE)) return s;
        if (!s->lengths[2]) continue; // Retry-After
        long status;
        if (curl_easy_getinfo(s->easy, CURLINFO_RESPONSE_CODE, &status) || retryable(status)) return s;
    }
    return NULL;
}

static void completions(CURLM *multi, Slot *slots, long count) {
    CURLMsg *msg;
    int left;
    while ((msg = curl_multi_info_read(multi, &left))) {
        if (msg->msg != CURLMSG_DONE) continue;
        for (long i = 0; i < count; i++) {
            Slot *s = &slots[i];
            if (s->easy == msg->easy_handle) {
                s->done = true;
                s->code = result(s, msg->data.result);
                break;
            }
        }
    }
}

static bool reply(const Slot *s, bool shared);

static bool perform(CURLM *multi, Slot *slots, long count, long jobs, bool refill, bool shared) {
    long next = 0, sent = 0;
    int running = 0;
    do {
        // Add only runnable transfers. libcurl starts its timeout on admission.
        while (next < count && running < jobs) {
            Slot *s = &slots[next++];
            if (s->code) {
                s->done = true;
                continue;
            }
            if (curl_multi_add_handle(multi, s->easy)) return false;
            s->added = true;
            running++;
        }
        if (curl_multi_perform(multi, &running)) return false;
        if (refill) completions(multi, slots, next);
        if (next < count && running < jobs) {
            const Slot *blocked = refill_blocker(slots, next);
            if (blocked) {
                // The window as a whole failed. End the flushed prefix with
                // a bodyless limit frame even if earlier slots are unfinished.
                if (blocked->window_limit && reply(blocked, false)) fflush(stdout);
                return false;
            }
        }
        if (refill && sent < next && slots[sent].done) {
            // Flush only a contiguous prefix. Preserve the headers for every
            // backoff check, including transfers whose bodies are incomplete.
            do {
                Slot *s = &slots[sent++];
                if (!reply(s, shared)) return false;
                release_body(s);
            } while (sent < next && slots[sent].done);
            if (fflush(stdout)) return false;
        }
        if (next < count && running < jobs) continue;
        if (running && curl_multi_poll(multi, NULL, 0, 1000, NULL)) return false;
    } while (running || next < count);
    if (!refill) completions(multi, slots, count);
    return !refill || sent == count;
}

static bool word(uint32_t v) {
    unsigned char b[] = {v & 255, (v >> 8) & 255, (v >> 16) & 255, v >> 24};
    return fwrite(b, 1, sizeof(b), stdout) == sizeof(b);
}

static bool reply(const Slot *s, bool shared) {
    if (!s->status && !s->code) return false;
    if (!word(s->code) || !word(s->status)) return false;
    for (size_t i = 0; i < FIELDS; i++) {
        if (!word(s->code ? 0 : s->lengths[i])) return false;
    }
    if (!word(s->code ? 0 : (uint32_t)s->used)) return false;
    if (s->code) return true;
    for (size_t i = 0; i < FIELDS; i++) {
        size_t n = s->lengths[i];
        if (fwrite(s->values[i], 1, n, stdout) != n) return false;
    }
    if (!s->used || (shared && s->used >= EXTERNAL)) return true;
    return fwrite(s->body, 1, s->used, stdout) == s->used;
}

static bool batch(Pool *p, Slot *slots, long count, long timeout, long limit, long jobs,
                  char *store, bool shared, bool refill) {
    p->remaining = STORE_BYTES;
    // Validate every input line before issuing the first GET.
    for (long i = 0; i < count; i++) {
        char raw[MAX_URL + 1];
        char *buffer = store ? store + i * SLOT_BYTES : NULL;
        if (line(raw, MAX_URL) != 1 ||
            !prepare(p, slots + i, raw, timeout, limit, buffer, refill ? &p->remaining : NULL)) return false;
    }
    if (!perform(p->multi, slots, count, jobs, refill, shared)) return false;
    for (long i = 0; i < count; i++) {
        Slot *s = slots + i;
        if (s->added && curl_multi_remove_handle(p->multi, s->easy)) return false;
        s->added = false;
        if (refill) continue;
        if (!reply(s, shared)) return false;
        release_body(s);
    }
    return fflush(stdout) == 0;
}

int main(void) {
    signal(SIGPIPE, SIG_IGN);
    if (curl_global_init(CURL_GLOBAL_DEFAULT)) return 1;
    int rc = 1;
    char *store = NULL;
    bool rolling_store = false;
    Pool p = {0};
    Slot *slots = calloc(MAX_REFILL, sizeof(Slot));
    if (!slots) goto done;
    const curl_version_info_data *info = curl_version_info(CURLVERSION_NOW);
    if (!info || info->version_num < 0x075800 || !(info->features & CURL_VERSION_SSL)) goto done;
    p.version = info->features & CURL_VERSION_HTTP2 ? CURL_HTTP_VERSION_2TLS : CURL_HTTP_VERSION_1_1;
    p.ca = getenv("CURL_CA_BUNDLE");
    if (!p.ca || !*p.ca) p.ca = getenv("SSL_CERT_FILE");
    if (p.ca && !*p.ca) p.ca = NULL;
    p.headers = curl_slist_append(NULL, "Accept-Encoding: gzip, deflate");
    if (!p.headers) goto done;

    for (;;) {
        char buf[65];
        int read = line(buf, sizeof(buf) - 1);
        if (read == 0) {
            rc = 0;
            break;
        }
        long count, timeout, limit, jobs;
        bool shared, early;
        if (read < 0 || !batch_header(buf, &count, &timeout, &limit, &jobs, &shared, &early)) break;
        if (shared && (!store || (early && !rolling_store))) break;
        // The first request always uses the standard pipe protocol.
        // Publish an offer only after it arrives. The parent cannot
        // probe a partially constructed store at the next request.
        if (!p.multi) {
            store = body_store(&rolling_store);
            p.multi = curl_multi_init();
            // The default idle cache scales with the attached easy handles.
            // Keep room for a full batch even as we remove handles between waves.
            if (!p.multi ||
                curl_multi_setopt(p.multi, CURLMOPT_MAX_TOTAL_CONNECTIONS, (long)MAX_BATCH) ||
                curl_multi_setopt(p.multi, CURLMOPT_MAXCONNECTS, (long)MAX_BATCH)) goto done;
        }
        // BSM2 gives each frame a fixed slot until the next batch. Older
        // clients never select the new store. Keep legacy BSM1 staging for
        // fixed batches, and leave BSI1 and BSR1 entirely on the pipe.
        char *mapping = shared || (!rolling_store && !early) ? store : NULL;
        if (!batch(&p, slots, count, timeout, limit, jobs, mapping, shared, early)) break;
    }
done:
    if (slots) {
        for (long i = 0; i < MAX_REFILL; i++) {
            Slot *s = slots + i;
            if (s->added) curl_multi_remove_handle(p.multi, s->easy);
            curl_easy_cleanup(s->easy);
            curl_url_cleanup(s->url);
            release_body(s);
        }
        free(slots);
    }
    if (p.multi) curl_multi_cleanup(p.multi);
    curl_slist_free_all(p.headers);
    curl_free(p.host);
    curl_free(p.port);
#ifdef __linux__
    if (store) {
        munmap(store, STORE_BYTES);
        close(3);
    }
#endif
    curl_global_cleanup();
    return rc;
}
