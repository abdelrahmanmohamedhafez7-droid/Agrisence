/*
 * F04 CP02-R2 trusted publisher forwarding adapter for Eclipse Mosquitto 2.0.x.
 *
 * STATUS: ISOLATED FEASIBILITY ADAPTER — loopback test harness only. This is not
 * production security qualification. It answers one question with executable
 * evidence: can the broker's OWN authenticated publisher identity be bound to the
 * exact application bytes a gateway receives?
 *
 * THIS IS A CP02-OWNED ADAPTATION, NOT THE A7 PLUGIN
 * --------------------------------------------------
 * A7's verified mechanism is
 *   docs/M3/parallel/A7/harness/plugin/a7_identity_forward.c  blob 5f28c654...
 * and its essential move is: read the authenticated principal from the broker's
 * own connection context (mosquitto_client_username(ed->client)) inside a
 * MOSQ_EVT_MESSAGE callback, and forward it out-of-band from the application
 * payload. A7's source is preserved unchanged and is NOT imported, merged or
 * cherry-picked; nothing here is copied verbatim from it. This file is a
 * separately owned CP02 implementation of the same broker-origin primitive.
 *
 * Why an adaptation was unavoidable: A7's envelope keys, its trusted prefix
 * ("a7/trusted/"), its synthetic-principal flag and its "a7-*" user properties
 * are A7 vocabulary and A7 synthetic authority. Importing them into F04 would
 * mean importing A7's authority model, which is prohibited. The CP02 adapter
 * therefore uses its own namespace and its own manifest keys.
 *
 * WHAT IT PROVES
 * --------------
 * A subscriber's TLS connection establishes the identity of the *subscriber*,
 * never of the *publisher* of an MQTT message. Without a broker-side hop, an
 * adapter can only guess who published. This plugin closes that gap: the
 * publisher identity written into the forwarded envelope comes from the
 * broker's authenticated connection context, which no device can set.
 *
 *   - The publisher principal is mosquitto_client_username(ed->client). It is
 *     never taken from the payload, the topic, the client identifier or MQTT
 *     user properties.
 *   - The client identifier is forwarded only as explicitly-labelled
 *     caller-selected metadata.
 *   - All caller-supplied properties are dropped except Message Expiry Interval,
 *     which is broker-enforced message lifetime and must survive.
 *   - The exact original application bytes are carried base64-encoded inside the
 *     envelope. The plugin never parses them.
 *   - The original source topic is carried so the receiver can bind bytes to the
 *     topic the publisher actually used.
 *
 * TRUST BOUNDARY
 * --------------
 * Messages already inside <prefix> are never re-processed, and the ACL denies
 * devices write access to <prefix># — so a device cannot forge an envelope. A
 * forged envelope would in any case lack the broker-derived fields, and the
 * receiver refuses an envelope whose publisher it cannot map server-side.
 *
 * OWNERSHIP
 * ---------
 * Mosquitto owns ed->topic, ed->payload and ed->properties and releases them
 * when it adopts a replacement. This plugin therefore never frees the existing
 * values; it only assigns new ones it allocated with mosquitto_calloc.
 *
 * Build: scripts/f04_broker/build_f04_plugin.sh
 */

#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "mosquitto.h"
#include "mosquitto_broker.h"
#include "mosquitto_plugin.h"
#include "mqtt_protocol.h"

#define F04_ENVELOPE_VERSION "1"
#define F04_MAX_PATTERNS 32
#define F04_PREFIX_MAX 256
#define F04_FIXED_OVERHEAD 512

struct f04_config {
    char trusted_prefix[F04_PREFIX_MAX];
    char *patterns[F04_MAX_PATTERNS];
    int pattern_count;
    bool require_authenticated;
};

struct f04_buf {
    char *p;
    size_t cap;
    size_t len;
};

static mosquitto_plugin_id_t *f04_pid = NULL;
static struct f04_config f04_cfg;

static const char f04_b64_alphabet[] =
    "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";

static size_t f04_b64_len(size_t n)
{
    return ((n + 2) / 3) * 4;
}

static void f04_b64_encode(const unsigned char *in, size_t n, char *out)
{
    size_t i = 0;
    size_t o = 0;

    while (i + 2 < n) {
        uint32_t v = ((uint32_t)in[i] << 16) | ((uint32_t)in[i + 1] << 8) | (uint32_t)in[i + 2];
        out[o++] = f04_b64_alphabet[(v >> 18) & 0x3F];
        out[o++] = f04_b64_alphabet[(v >> 12) & 0x3F];
        out[o++] = f04_b64_alphabet[(v >> 6) & 0x3F];
        out[o++] = f04_b64_alphabet[v & 0x3F];
        i += 3;
    }
    if (i < n) {
        uint32_t v = (uint32_t)in[i] << 16;
        bool two = (i + 1 < n);
        if (two) {
            v |= (uint32_t)in[i + 1] << 8;
        }
        out[o++] = f04_b64_alphabet[(v >> 18) & 0x3F];
        out[o++] = f04_b64_alphabet[(v >> 12) & 0x3F];
        out[o++] = two ? f04_b64_alphabet[(v >> 6) & 0x3F] : '=';
        out[o++] = '=';
    }
    out[o] = '\0';
}

static size_t f04_json_escaped_len(const char *s)
{
    size_t n = 0;

    if (s == NULL) {
        return 4; /* null */
    }
    for (; *s != '\0'; s++) {
        unsigned char c = (unsigned char)*s;
        if (c == '"' || c == '\\') {
            n += 2;
        } else if (c < 0x20) {
            n += 6; /* \u00XX */
        } else {
            n += 1;
        }
    }
    return n;
}

static size_t f04_json_escape(const char *s, char *out)
{
    size_t o = 0;

    if (s == NULL) {
        memcpy(out, "null", 4);
        out[4] = '\0';
        return 4;
    }
    for (; *s != '\0'; s++) {
        unsigned char c = (unsigned char)*s;
        if (c == '"' || c == '\\') {
            out[o++] = '\\';
            out[o++] = (char)c;
        } else if (c < 0x20) {
            o += (size_t)snprintf(out + o, 7, "\\u%04x", (unsigned int)c);
        } else {
            out[o++] = (char)c;
        }
    }
    out[o] = '\0';
    return o;
}

static void f04_buf_add(struct f04_buf *b, const char *s, size_t n)
{
    if (b->p == NULL || b->len + n + 1 > b->cap) {
        return; /* caller sized the buffer; never overflow */
    }
    memcpy(b->p + b->len, s, n);
    b->len += n;
    b->p[b->len] = '\0';
}

static void f04_buf_addstr(struct f04_buf *b, const char *s)
{
    f04_buf_add(b, s, strlen(s));
}

static void f04_buf_addf(struct f04_buf *b, const char *fmt, ...)
{
    va_list ap;
    int n;

    if (b->p == NULL || b->len + 1 >= b->cap) {
        return;
    }
    va_start(ap, fmt);
    n = vsnprintf(b->p + b->len, b->cap - b->len, fmt, ap);
    va_end(ap);
    if (n < 0) {
        return;
    }
    if ((size_t)n >= b->cap - b->len) {
        b->len = b->cap - 1;
        b->p[b->len] = '\0';
        return;
    }
    b->len += (size_t)n;
}

static void f04_buf_addjson(struct f04_buf *b, const char *s)
{
    size_t need;

    if (s == NULL) {
        f04_buf_addstr(b, "null");
        return;
    }
    need = f04_json_escaped_len(s) + 2; /* surrounding quotes */
    if (b->p == NULL || b->len + need + 1 > b->cap) {
        return;
    }
    b->p[b->len++] = '"';
    b->len += f04_json_escape(s, b->p + b->len);
    b->p[b->len++] = '"';
    b->p[b->len] = '\0';
}

static char *f04_build_envelope(const char *publisher, const char *client_id,
                                const char *topic, uint8_t qos, bool retain,
                                const void *payload, uint32_t payloadlen,
                                size_t *out_len)
{
    size_t cap;
    char *buf;
    struct f04_buf b;

    cap = F04_FIXED_OVERHEAD
        + f04_json_escaped_len(publisher)
        + f04_json_escaped_len(client_id)
        + f04_json_escaped_len(topic)
        + f04_b64_len((size_t)payloadlen)
        + 1;

    buf = mosquitto_calloc(1, cap);
    if (buf == NULL) {
        return NULL;
    }
    b.p = buf;
    b.cap = cap;
    b.len = 0;

    /*
     * The keys are CP02-owned. "f04_publisher" is the broker's authenticated
     * username for the PUBLISHING connection -- the one field a device cannot
     * influence. "f04_client_id" is explicitly labelled caller-selected because
     * a client chooses its own client id.
     */
    f04_buf_addstr(&b, "{\"f04_envelope\":\"" F04_ENVELOPE_VERSION "\",\"f04_authenticated\":");
    f04_buf_addstr(&b, publisher != NULL ? "true" : "false");
    f04_buf_addstr(&b, ",\"f04_publisher\":");
    f04_buf_addjson(&b, publisher);
    f04_buf_addstr(&b, ",\"f04_client_id_caller_selected\":");
    f04_buf_addjson(&b, client_id);
    f04_buf_addstr(&b, ",\"f04_source_topic\":");
    f04_buf_addjson(&b, topic);
    f04_buf_addf(&b, ",\"f04_qos\":%u,\"f04_retain\":%s,\"f04_payload_len\":%u,\"f04_payload_b64\":\"",
                 (unsigned int)qos, retain ? "true" : "false", (unsigned int)payloadlen);
    if (payloadlen > 0 && payload != NULL) {
        size_t need = f04_b64_len((size_t)payloadlen);
        if (b.len + need + 3 <= b.cap) {
            f04_b64_encode((const unsigned char *)payload, (size_t)payloadlen, b.p + b.len);
            b.len += need;
        }
    }
    f04_buf_addstr(&b, "\"}");

    *out_len = b.len;
    return buf;
}

static int f04_forward(struct mosquitto_evt_message *ed, const char *publisher,
                       const char *client_id)
{
    size_t prefix_len = strlen(f04_cfg.trusted_prefix);
    size_t topic_len = strlen(ed->topic);
    char *new_topic = NULL;
    char *env = NULL;
    size_t env_len = 0;
    mosquitto_property *newprops = NULL;
    uint32_t expiry = 0;

    new_topic = mosquitto_calloc(1, prefix_len + topic_len + 1);
    if (new_topic == NULL) {
        return MOSQ_ERR_NOMEM;
    }
    memcpy(new_topic, f04_cfg.trusted_prefix, prefix_len);
    memcpy(new_topic + prefix_len, ed->topic, topic_len);
    new_topic[prefix_len + topic_len] = '\0';

    env = f04_build_envelope(publisher, client_id, ed->topic, ed->qos, ed->retain,
                             ed->payload, ed->payloadlen, &env_len);
    if (env == NULL) {
        mosquitto_free(new_topic);
        return MOSQ_ERR_NOMEM;
    }

    /*
     * Message Expiry Interval is broker-enforced publisher lifetime, not caller
     * identity metadata, so it is the one property carried across. Everything
     * else the caller set is dropped rather than forwarded: a receiver must
     * never be able to mistake a caller-supplied property for broker provenance.
     */
    if (ed->properties != NULL &&
        mosquitto_property_read_int32(ed->properties, MQTT_PROP_MESSAGE_EXPIRY_INTERVAL,
                                      &expiry, false) != NULL) {
        int rc = mosquitto_property_add_int32(&newprops, MQTT_PROP_MESSAGE_EXPIRY_INTERVAL, expiry);
        if (rc != MOSQ_ERR_SUCCESS) {
            mosquitto_property_free_all(&newprops);
            mosquitto_free(new_topic);
            mosquitto_free(env);
            return rc;
        }
    }

    mosquitto_log_printf(MOSQ_LOG_DEBUG,
                         "F04-PLUGIN forward publisher=%s client=%s src=%s dst=%s qos=%u retain=%d rawlen=%u envlen=%zu",
                         publisher != NULL ? publisher : "(none)",
                         client_id != NULL ? client_id : "(none)",
                         ed->topic, new_topic, (unsigned int)ed->qos,
                         (int)ed->retain, (unsigned int)ed->payloadlen, env_len);

    /* Broker owns the previous values and releases them on adoption. */
    ed->properties = newprops;
    ed->topic = new_topic;
    ed->payload = env;
    ed->payloadlen = (uint32_t)env_len;
    return MOSQ_ERR_SUCCESS;
}

static int f04_cb_message(int event, void *event_data, void *userdata)
{
    struct mosquitto_evt_message *ed = event_data;
    const char *publisher = NULL;
    const char *client_id = NULL;
    bool matched = false;
    int i;

    (void)event;
    (void)userdata;

    if (ed == NULL || ed->topic == NULL) {
        return MOSQ_ERR_SUCCESS;
    }

    /* Never re-process anything that already lives in the trusted namespace. */
    if (f04_cfg.trusted_prefix[0] != '\0' &&
        strncmp(ed->topic, f04_cfg.trusted_prefix, strlen(f04_cfg.trusted_prefix)) == 0) {
        return MOSQ_ERR_SUCCESS;
    }

    for (i = 0; i < f04_cfg.pattern_count; i++) {
        matched = false;
        if (mosquitto_topic_matches_sub(f04_cfg.patterns[i], ed->topic, &matched) != MOSQ_ERR_SUCCESS) {
            continue;
        }
        if (matched) {
            break;
        }
    }
    if (!matched) {
        return MOSQ_ERR_SUCCESS;
    }

    /*
     * THE BROKER-ORIGIN HOP. mosquitto_client_username() reads the username the
     * broker established for THIS publishing connection during authentication.
     * With require_certificate + use_identity_as_username that is the verified
     * client certificate subject. It cannot be set by the publisher's payload,
     * topic, client id or user properties.
     */
    if (ed->client != NULL) {
        publisher = mosquitto_client_username(ed->client);
        client_id = mosquitto_client_id(ed->client);
    }

    if (f04_cfg.require_authenticated && publisher == NULL) {
        /*
         * Fail closed. An unauthenticated publisher must not be forwarded with a
         * partial envelope that a receiver might accept: the correct behaviour is
         * to leave the message alone so it can never be mistaken for a trusted
         * observation. The receiving boundary refuses anything outside the
         * trusted prefix, so dropping the forward is a refusal, not a bypass.
         */
        mosquitto_log_printf(MOSQ_LOG_WARNING,
                             "F04-PLUGIN refusing to forward unauthenticated publish on %s",
                             ed->topic);
        return MOSQ_ERR_SUCCESS;
    }

    return f04_forward(ed, publisher, client_id);
}

int mosquitto_plugin_version(int supported_version_count, const int *supported_versions)
{
    int i;

    for (i = 0; i < supported_version_count; i++) {
        if (supported_versions[i] == 5) {
            return 5;
        }
    }
    return -1;
}

int mosquitto_plugin_init(mosquitto_plugin_id_t *identifier, void **userdata,
                          struct mosquitto_opt *opts, int opt_count)
{
    int i;

    memset(&f04_cfg, 0, sizeof(f04_cfg));
    f04_cfg.require_authenticated = true;
    snprintf(f04_cfg.trusted_prefix, sizeof(f04_cfg.trusted_prefix), "f04/trusted/");

    for (i = 0; i < opt_count; i++) {
        if (opts[i].key == NULL || opts[i].value == NULL) {
            continue;
        }
        if (!strcmp(opts[i].key, "f04_trusted_prefix")) {
            snprintf(f04_cfg.trusted_prefix, sizeof(f04_cfg.trusted_prefix), "%s", opts[i].value);
        } else if (!strcmp(opts[i].key, "f04_source_pattern")) {
            if (f04_cfg.pattern_count >= F04_MAX_PATTERNS) {
                mosquitto_log_printf(MOSQ_LOG_ERR, "F04-PLUGIN too many f04_source_pattern entries");
                return MOSQ_ERR_INVAL;
            }
            f04_cfg.patterns[f04_cfg.pattern_count] = mosquitto_strdup(opts[i].value);
            if (f04_cfg.patterns[f04_cfg.pattern_count] == NULL) {
                return MOSQ_ERR_NOMEM;
            }
            f04_cfg.pattern_count++;
        } else if (!strcmp(opts[i].key, "f04_require_authenticated")) {
            f04_cfg.require_authenticated = strcmp(opts[i].value, "false") != 0;
        }
    }

    if (f04_cfg.pattern_count == 0) {
        mosquitto_log_printf(MOSQ_LOG_ERR, "F04-PLUGIN refusing to start: no f04_source_pattern configured");
        return MOSQ_ERR_INVAL;
    }
    if (f04_cfg.trusted_prefix[0] == '\0') {
        mosquitto_log_printf(MOSQ_LOG_ERR, "F04-PLUGIN refusing to start: empty f04_trusted_prefix");
        return MOSQ_ERR_INVAL;
    }

    if (userdata != NULL) {
        *userdata = &f04_cfg;
    }
    f04_pid = identifier;

    return mosquitto_callback_register(f04_pid, MOSQ_EVT_MESSAGE, f04_cb_message, NULL, NULL);
}

int mosquitto_plugin_cleanup(void *userdata, struct mosquitto_opt *opts, int opt_count)
{
    int i;

    (void)userdata;
    (void)opts;
    (void)opt_count;

    if (f04_pid != NULL) {
        mosquitto_callback_unregister(f04_pid, MOSQ_EVT_MESSAGE, f04_cb_message, NULL);
    }
    for (i = 0; i < f04_cfg.pattern_count; i++) {
        mosquitto_free(f04_cfg.patterns[i]);
    }
    return MOSQ_ERR_SUCCESS;
}
