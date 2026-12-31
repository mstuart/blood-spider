// BSP1 is a private, one-origin GET transport. Blood owns crawl policy.
#include <curl/curl.h>
#include <signal.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>

enum { MAX_BATCH = 16, MAX_URL = 8192, MAX_VALUE = 8192 };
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
} Pool;

typedef struct {
    CURLU *url;
    CURL *easy;
    bool added, trailers;
    unsigned seen;
    uint32_t code, status, lengths[FIELDS];
    char values[FIELDS][MAX_VALUE];
    size_t limit, used;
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

static bool batch_header(char *s, long *count, long *timeout, long *limit) {
    if (strncmp(s, "BSP1 ", 5)) return false;
    s += 5;
    long *fields[] = {count, timeout, limit};
    for (int i = 0; i < 3; ++i) {
        if (*s < '1' || *s > '9') return false;
        *fields[i] = strtol(s, &s, 10);
        if (*s++ != (i == 2 ? '\0' : ' ')) return false;
    }
    return *count <= MAX_BATCH && *timeout <= 120000 &&
           (*limit == 524288 || *limit == 2097152);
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
        s->trailers = false;
        memset(s->lengths, 0, sizeof(s->lengths));
        return n;
    }
    if (*data == '\r' || *data == '\n') {
        s->trailers = true;
        return n;
    }
    if (ows(*data)) goto invalid;
    for (size_t i = 0; i < FIELDS; i++) {
        size_t k = strlen(names[i]);
        if (n <= k || strncasecmp(data, names[i], k)) continue;
        if (ows(data[k])) goto invalid;
        if (data[k] != ':') continue;
        if (s->trailers || (s->seen & (1u << i))) goto invalid;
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

static bool prepare(Pool *p, Slot *s, const char *raw, long timeout, long limit) {
    s->url = curl_url();
    if (!s->url) return false;
    if (!same_origin(p, s->url, raw)) {
        s->code = TRANSPORT;
        return true;
    }
    s->limit = (size_t)limit;
    s->body = malloc(s->limit);
    s->easy = curl_easy_init();
    if (!s->body || !s->easy) return false;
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
    SET(CURLOPT_TIMEOUT_MS, timeout);
    SET(CURLOPT_MAXFILESIZE_LARGE, (curl_off_t)limit);
    SET(CURLOPT_USERAGENT, "BloodSpider/0.10.0");
    SET(CURLOPT_HTTPHEADER, p->headers);
    SET(CURLOPT_HTTP_CONTENT_DECODING, 0L);
    SET(CURLOPT_WRITEFUNCTION, body);
    SET(CURLOPT_WRITEDATA, s);
    SET(CURLOPT_HEADERFUNCTION, header);
    SET(CURLOPT_HEADERDATA, s);
#undef SET
    if (curl_multi_add_handle(p->multi, s->easy)) return false;
    s->added = true;
    return true;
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
        case CURLE_PARTIAL_FILE:
        case CURLE_GOT_NOTHING:
        case CURLE_SEND_ERROR:
        case CURLE_RECV_ERROR:
        case CURLE_HTTP2_STREAM:
            return TRANSIENT;
        case CURLE_OPERATION_TIMEDOUT: return TIMEOUT;
        case CURLE_FILESIZE_EXCEEDED: return TOO_LARGE;
        default: return TRANSPORT;
    }
}

static bool perform(CURLM *multi, Slot *slots, long count) {
    int running;
    do {
        if (curl_multi_perform(multi, &running)) return false;
        if (running && curl_multi_poll(multi, NULL, 0, 1000, NULL)) return false;
    } while (running);

    CURLMsg *msg;
    int left;
    while ((msg = curl_multi_info_read(multi, &left))) {
        if (msg->msg != CURLMSG_DONE) continue;
        for (long i = 0; i < count; i++) {
            Slot *s = &slots[i];
            if (s->easy == msg->easy_handle) {
                s->code = result(s, msg->data.result);
                break;
            }
        }
    }
    return true;
}

static bool word(uint32_t v) {
    unsigned char b[] = {v & 255, (v >> 8) & 255, (v >> 16) & 255, v >> 24};
    return fwrite(b, 1, sizeof(b), stdout) == sizeof(b);
}

static bool reply(const Slot *s) {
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
    return fwrite(s->body, 1, s->used, stdout) == s->used;
}

static bool batch(Pool *p, long count, long timeout, long limit) {
    Slot *slots = calloc((size_t)count, sizeof(Slot));
    if (!slots) return false;
    bool ok = false;
    for (long i = 0; i < count; i++) {
        char raw[MAX_URL + 1];
        if (line(raw, MAX_URL) != 1 || !prepare(p, slots + i, raw, timeout, limit)) goto done;
    }
    if (!perform(p->multi, slots, count)) goto done;
    for (long i = 0; i < count; i++) {
        if (!reply(slots + i)) goto done;
    }
    ok = fflush(stdout) == 0;
done:
    for (long i = 0; i < count; i++) {
        Slot *s = slots + i;
        if (s->added) curl_multi_remove_handle(p->multi, s->easy);
        curl_easy_cleanup(s->easy);
        curl_url_cleanup(s->url);
        free(s->body);
    }
    free(slots);
    return ok;
}

int main(void) {
    signal(SIGPIPE, SIG_IGN);
    if (curl_global_init(CURL_GLOBAL_DEFAULT)) return 1;
    int rc = 1;
    Pool p = {0};
    const curl_version_info_data *info = curl_version_info(CURLVERSION_NOW);
    if (!info || info->version_num < 0x075800 || !(info->features & CURL_VERSION_SSL)) goto done;
    p.version = info->features & CURL_VERSION_HTTP2 ? CURL_HTTP_VERSION_2TLS : CURL_HTTP_VERSION_1_1;
    p.ca = getenv("CURL_CA_BUNDLE");
    if (!p.ca || !*p.ca) p.ca = getenv("SSL_CERT_FILE");
    if (p.ca && !*p.ca) p.ca = NULL;
    p.headers = curl_slist_append(NULL, "Accept-Encoding: gzip, deflate");
    p.multi = curl_multi_init();
    if (!p.headers || !p.multi ||
        curl_multi_setopt(p.multi, CURLMOPT_MAX_TOTAL_CONNECTIONS, (long)MAX_BATCH)) goto done;

    for (;;) {
        char buf[65];
        int read = line(buf, sizeof(buf) - 1);
        if (read == 0) {
            rc = 0;
            break;
        }
        long count, timeout, limit;
        if (read < 0 || !batch_header(buf, &count, &timeout, &limit) ||
            !batch(&p, count, timeout, limit)) break;
    }
done:
    if (p.multi) curl_multi_cleanup(p.multi);
    curl_slist_free_all(p.headers);
    curl_free(p.host);
    curl_free(p.port);
    curl_global_cleanup();
    return rc;
}
