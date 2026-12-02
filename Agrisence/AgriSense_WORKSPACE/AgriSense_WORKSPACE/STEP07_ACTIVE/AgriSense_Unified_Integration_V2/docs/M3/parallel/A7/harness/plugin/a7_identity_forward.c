/*
 * A7-CP01 isolated feasibility adapter: broker-side authenticated publisher
 * principal propagation for Eclipse Mosquitto 2.0.x.
 *
 * STATUS: NON-PRODUCTION FEASIBILITY ADAPTER. Synthetic principals only.
 * This is not the future F04 gateway, not an authorization component, not a
 * replay or command authority. It exists only to answer one question with
 * executable evidence: can the authenticated publisher principal of an MQTT
 * connection reach a server-owned boundary without trusting anything the
 * device controls?
 *
 * Mechanisms (plugin_opt_a7_mode):
 *
 *   envelope  Messages published on a configured source pattern are moved to
 *             <a7_trusted_prefix><original topic> and their payload is replaced
 *             by a JSON envelope carrying broker-derived metadata plus the
 *             exact original application bytes (base64). The plugin never
 *             parses the application payload; the raw bytes are recoverable
 *             byte-for-byte by the receiver.
 *
 *   property  Topic and payload are untouched. Every caller-supplied MQTT 5
 *             property except Message Expiry Interval is dropped and
 *             broker-generated user properties carry the authenticated
 *             principal. An MQTT 3.1.1 receiver gets no properties at all, so
 *             this mechanism requires MQTT 5 on the receiving boundary.
 *
 * Trust notes:
 *   - The principal is read from the broker's own authenticated connection
 *     context (mosquitto_client_username). It is never taken from the payload,
 *     the topic, MQTT user properties or the client identifier.
 *   - The client identifier is reported as caller-selected metadata only.
 *   - The plugin never frees the message's existing topic, payload or property
 *     list. The broker owns those and releases them when it adopts a
 *     replacement (see src/plugin.c, plugin__handle_message).
 *
 * Build: see build_plugin.sh in this directory.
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

#define A7_ENVELOPE_VERSION "1"
#define A7_MAX_PATTERNS 32
#define A7_PREFIX_MAX 256
#define A7_FIXED_OVERHEAD 512

#define A7_PROP_AUTHENTICATED "a7-authenticated"
#define A7_PROP_PRINCIPAL "a7-authenticated-principal"
#define A7_PROP_CLIENT_ID "a7-client-id"
#define A7_PROP_SOURCE_TOPIC "a7-source-topic"
#define A7_PROP_SYNTHETIC "a7-synthetic"

enum a7_mode {
	A7_MODE_ENVELOPE = 0,
	A7_MODE_PROPERTY = 1
};

struct a7_config {
	enum a7_mode mode;
	char trusted_prefix[A7_PREFIX_MAX];
	char *patterns[A7_MAX_PATTERNS];
	int pattern_count;
};

struct a7_buf {
	char *p;
	size_t cap;
	size_t len;
};

static mosquitto_plugin_id_t *a7_pid = NULL;
static struct a7_config a7_cfg;

static const char a7_b64_alphabet[] =
	"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";

static size_t a7_b64_len(size_t n)
{
	return ((n + 2) / 3) * 4;
}

static void a7_b64_encode(const unsigned char *in, size_t n, char *out)
{
	size_t i = 0;
	size_t o = 0;

	while (i + 2 < n) {
		uint32_t v = ((uint32_t)in[i] << 16) | ((uint32_t)in[i + 1] << 8) | (uint32_t)in[i + 2];
		out[o++] = a7_b64_alphabet[(v >> 18) & 0x3F];
		out[o++] = a7_b64_alphabet[(v >> 12) & 0x3F];
		out[o++] = a7_b64_alphabet[(v >> 6) & 0x3F];
		out[o++] = a7_b64_alphabet[v & 0x3F];
		i += 3;
	}
	if (i < n) {
		uint32_t v = (uint32_t)in[i] << 16;
		bool two = (i + 1 < n);
		if (two) {
			v |= (uint32_t)in[i + 1] << 8;
		}
		out[o++] = a7_b64_alphabet[(v >> 18) & 0x3F];
		out[o++] = a7_b64_alphabet[(v >> 12) & 0x3F];
		out[o++] = two ? a7_b64_alphabet[(v >> 6) & 0x3F] : '=';
		out[o++] = '=';
	}
	out[o] = '\0';
}

static size_t a7_json_escaped_len(const char *s)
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

static size_t a7_json_escape(const char *s, char *out)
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

static void a7_buf_add(struct a7_buf *b, const char *s, size_t n)
{
	if (b->p == NULL || b->len + n + 1 > b->cap) {
		return; /* caller sized the buffer; never overflow */
	}
	memcpy(b->p + b->len, s, n);
	b->len += n;
	b->p[b->len] = '\0';
}

static void a7_buf_addstr(struct a7_buf *b, const char *s)
{
	a7_buf_add(b, s, strlen(s));
}

static void a7_buf_addf(struct a7_buf *b, const char *fmt, ...)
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

static void a7_buf_addjson(struct a7_buf *b, const char *s)
{
	size_t need;

	if (s == NULL) {
		a7_buf_addstr(b, "null");
		return;
	}
	need = a7_json_escaped_len(s) + 2; /* surrounding quotes */
	if (b->p == NULL || b->len + need + 1 > b->cap) {
		return;
	}
	b->p[b->len++] = '"';
	b->len += a7_json_escape(s, b->p + b->len);
	b->p[b->len++] = '"';
	b->p[b->len] = '\0';
}

static char *a7_build_envelope(const char *username, const char *client_id, const char *topic,
		uint8_t qos, bool retain, const void *payload, uint32_t payloadlen, size_t *out_len)
{
	size_t cap;
	char *buf;
	struct a7_buf b;

	cap = A7_FIXED_OVERHEAD
		+ a7_json_escaped_len(username)
		+ a7_json_escaped_len(client_id)
		+ a7_json_escaped_len(topic)
		+ a7_b64_len((size_t)payloadlen)
		+ 1;

	buf = mosquitto_calloc(1, cap);
	if (buf == NULL) {
		return NULL;
	}
	b.p = buf;
	b.cap = cap;
	b.len = 0;

	a7_buf_addstr(&b, "{\"a7_envelope\":\"" A7_ENVELOPE_VERSION "\",\"a7_synthetic\":true,\"a7_authenticated\":");
	a7_buf_addstr(&b, username != NULL ? "true" : "false");
	a7_buf_addstr(&b, ",\"a7_authenticated_username\":");
	a7_buf_addjson(&b, username);
	a7_buf_addstr(&b, ",\"a7_client_id\":");
	a7_buf_addjson(&b, client_id);
	a7_buf_addstr(&b, ",\"a7_source_topic\":");
	a7_buf_addjson(&b, topic);
	a7_buf_addf(&b, ",\"a7_qos\":%u,\"a7_retain\":%s,\"a7_payload_len\":%u,\"a7_payload_b64\":\"",
			(unsigned int)qos, retain ? "true" : "false", (unsigned int)payloadlen);
	if (payloadlen > 0 && payload != NULL) {
		size_t need = a7_b64_len((size_t)payloadlen);
		if (b.len + need + 3 <= b.cap) {
			a7_b64_encode((const unsigned char *)payload, (size_t)payloadlen, b.p + b.len);
			b.len += need;
		}
	}
	a7_buf_addstr(&b, "\"}");

	*out_len = b.len;
	return buf;
}

static int a7_wrap_envelope(struct mosquitto_evt_message *ed, const char *username, const char *client_id)
{
	size_t prefix_len = strlen(a7_cfg.trusted_prefix);
	size_t topic_len = strlen(ed->topic);
	char *new_topic = NULL;
	char *env = NULL;
	size_t env_len = 0;

	new_topic = mosquitto_calloc(1, prefix_len + topic_len + 1);
	if (new_topic == NULL) {
		return MOSQ_ERR_NOMEM;
	}
	memcpy(new_topic, a7_cfg.trusted_prefix, prefix_len);
	memcpy(new_topic + prefix_len, ed->topic, topic_len);
	new_topic[prefix_len + topic_len] = '\0';

	env = a7_build_envelope(username, client_id, ed->topic, ed->qos, ed->retain,
			ed->payload, ed->payloadlen, &env_len);
	if (env == NULL) {
		mosquitto_free(new_topic);
		return MOSQ_ERR_NOMEM;
	}

	mosquitto_log_printf(MOSQ_LOG_DEBUG,
			"A7-PLUGIN envelope user=%s client=%s src=%s dst=%s qos=%u retain=%d rawlen=%u envlen=%zu",
			username != NULL ? username : "(none)",
			client_id != NULL ? client_id : "(none)",
			ed->topic, new_topic, (unsigned int)ed->qos, (int)ed->retain,
			(unsigned int)ed->payloadlen, env_len);

	/* Do not forward caller-controlled properties. Preserve expiry so the
	 * broker can still enforce the publisher's message lifetime. */
	mosquitto_property *newprops = NULL;
	uint32_t expiry = 0;
	if (ed->properties != NULL &&
	    mosquitto_property_read_int32(ed->properties, MQTT_PROP_MESSAGE_EXPIRY_INTERVAL, &expiry, false) != NULL) {
		int rc = mosquitto_property_add_int32(&newprops, MQTT_PROP_MESSAGE_EXPIRY_INTERVAL, expiry);
		if (rc != MOSQ_ERR_SUCCESS) {
			mosquitto_property_free_all(&newprops);
			mosquitto_free(new_topic);
			mosquitto_free(env);
			return rc;
		}
	}
	ed->properties = newprops;
	ed->topic = new_topic;
	ed->payload = env;
	ed->payloadlen = (uint32_t)env_len;
	return MOSQ_ERR_SUCCESS;
}

static int a7_add_trusted_properties(struct mosquitto_evt_message *ed, const char *username, const char *client_id)
{
	mosquitto_property *newprops = NULL;
	uint32_t expiry = 0;
	bool have_expiry = false;

	if (ed->properties != NULL &&
			mosquitto_property_read_int32(ed->properties, MQTT_PROP_MESSAGE_EXPIRY_INTERVAL, &expiry, false) != NULL) {
		have_expiry = true;
	}

	/*
	 * Build a replacement list. The previous list stays owned by the broker,
	 * which releases it when it adopts this one; it must not be freed here.
	 */
	int rc;
	if (have_expiry) {
		rc = mosquitto_property_add_int32(&newprops, MQTT_PROP_MESSAGE_EXPIRY_INTERVAL, expiry);
		if (rc != MOSQ_ERR_SUCCESS) goto fail;
	}
	rc = mosquitto_property_add_string_pair(&newprops, MQTT_PROP_USER_PROPERTY,
			A7_PROP_AUTHENTICATED, username != NULL ? "true" : "false");
	if (rc != MOSQ_ERR_SUCCESS) goto fail;
	if (username != NULL) {
		rc = mosquitto_property_add_string_pair(&newprops, MQTT_PROP_USER_PROPERTY, A7_PROP_PRINCIPAL, username);
		if (rc != MOSQ_ERR_SUCCESS) goto fail;
	}
	if (client_id != NULL) {
		rc = mosquitto_property_add_string_pair(&newprops, MQTT_PROP_USER_PROPERTY, A7_PROP_CLIENT_ID, client_id);
		if (rc != MOSQ_ERR_SUCCESS) goto fail;
	}
	rc = mosquitto_property_add_string_pair(&newprops, MQTT_PROP_USER_PROPERTY, A7_PROP_SOURCE_TOPIC, ed->topic);
	if (rc != MOSQ_ERR_SUCCESS) goto fail;
	rc = mosquitto_property_add_string_pair(&newprops, MQTT_PROP_USER_PROPERTY, A7_PROP_SYNTHETIC, "true");
	if (rc != MOSQ_ERR_SUCCESS) goto fail;

	mosquitto_log_printf(MOSQ_LOG_DEBUG,
			"A7-PLUGIN property user=%s client=%s src=%s rawlen=%u caller_props_dropped=%s",
			username != NULL ? username : "(none)",
			client_id != NULL ? client_id : "(none)",
			ed->topic, (unsigned int)ed->payloadlen,
			ed->properties != NULL ? "yes" : "none-present");

	ed->properties = newprops;
	return MOSQ_ERR_SUCCESS;

fail:
	/* Do not alter the original broker-owned list on an error. Mosquitto's
	 * plugin dispatcher adopts changed pointers even when the callback fails. */
	mosquitto_property_free_all(&newprops);
	return rc;
}

static int a7_cb_message(int event, void *event_data, void *userdata)
{
	struct mosquitto_evt_message *ed = event_data;
	const char *username = NULL;
	const char *client_id = NULL;
	bool matched = false;
	int i;

	(void)event;
	(void)userdata;

	if (ed == NULL || ed->topic == NULL) {
		return MOSQ_ERR_SUCCESS;
	}

	/* Never re-process anything that already lives in the trusted namespace. */
	if (a7_cfg.trusted_prefix[0] != '\0' &&
			strncmp(ed->topic, a7_cfg.trusted_prefix, strlen(a7_cfg.trusted_prefix)) == 0) {
		return MOSQ_ERR_SUCCESS;
	}

	for (i = 0; i < a7_cfg.pattern_count; i++) {
		matched = false;
		if (mosquitto_topic_matches_sub(a7_cfg.patterns[i], ed->topic, &matched) != MOSQ_ERR_SUCCESS) {
			continue;
		}
		if (matched) {
			break;
		}
	}
	if (!matched) {
		return MOSQ_ERR_SUCCESS;
	}

	if (ed->client != NULL) {
		username = mosquitto_client_username(ed->client);
		client_id = mosquitto_client_id(ed->client);
	}

	if (a7_cfg.mode == A7_MODE_PROPERTY) {
		return a7_add_trusted_properties(ed, username, client_id);
	}
	return a7_wrap_envelope(ed, username, client_id);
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

int mosquitto_plugin_init(mosquitto_plugin_id_t *identifier, void **userdata, struct mosquitto_opt *opts, int opt_count)
{
	int i;

	memset(&a7_cfg, 0, sizeof(a7_cfg));
	a7_cfg.mode = A7_MODE_ENVELOPE;
	snprintf(a7_cfg.trusted_prefix, sizeof(a7_cfg.trusted_prefix), "a7/trusted/");

	for (i = 0; i < opt_count; i++) {
		if (opts[i].key == NULL || opts[i].value == NULL) {
			continue;
		}
		if (!strcmp(opts[i].key, "a7_mode")) {
			if (!strcmp(opts[i].value, "property")) {
				a7_cfg.mode = A7_MODE_PROPERTY;
			} else if (!strcmp(opts[i].value, "envelope")) {
				a7_cfg.mode = A7_MODE_ENVELOPE;
			} else {
				mosquitto_log_printf(MOSQ_LOG_ERR, "A7-PLUGIN invalid a7_mode '%s'", opts[i].value);
				return MOSQ_ERR_INVAL;
			}
		} else if (!strcmp(opts[i].key, "a7_trusted_prefix")) {
			snprintf(a7_cfg.trusted_prefix, sizeof(a7_cfg.trusted_prefix), "%s", opts[i].value);
		} else if (!strcmp(opts[i].key, "a7_source_pattern")) {
			if (a7_cfg.pattern_count >= A7_MAX_PATTERNS) {
				mosquitto_log_printf(MOSQ_LOG_ERR, "A7-PLUGIN too many a7_source_pattern entries");
				return MOSQ_ERR_INVAL;
			}
			a7_cfg.patterns[a7_cfg.pattern_count] = mosquitto_strdup(opts[i].value);
			if (a7_cfg.patterns[a7_cfg.pattern_count] == NULL) {
				return MOSQ_ERR_NOMEM;
			}
			a7_cfg.pattern_count++;
		}
	}

	if (a7_cfg.pattern_count == 0) {
		mosquitto_log_printf(MOSQ_LOG_ERR, "A7-PLUGIN refusing to start: no a7_source_pattern configured");
		return MOSQ_ERR_INVAL;
	}
	if (a7_cfg.mode == A7_MODE_ENVELOPE && a7_cfg.trusted_prefix[0] == '\0') {
		mosquitto_log_printf(MOSQ_LOG_ERR, "A7-PLUGIN refusing to start: empty a7_trusted_prefix in envelope mode");
		return MOSQ_ERR_INVAL;
	}

	if (userdata != NULL) {
		*userdata = &a7_cfg;
	}
	a7_pid = identifier;

	mosquitto_log_printf(MOSQ_LOG_NOTICE, "A7-PLUGIN init mode=%s trusted_prefix=%s source_patterns=%d",
			a7_cfg.mode == A7_MODE_PROPERTY ? "property" : "envelope",
			a7_cfg.trusted_prefix, a7_cfg.pattern_count);

	return mosquitto_callback_register(a7_pid, MOSQ_EVT_MESSAGE, a7_cb_message, NULL, NULL);
}

int mosquitto_plugin_cleanup(void *userdata, struct mosquitto_opt *opts, int opt_count)
{
	int i;
	int rc;

	(void)userdata;
	(void)opts;
	(void)opt_count;

	rc = mosquitto_callback_unregister(a7_pid, MOSQ_EVT_MESSAGE, a7_cb_message, NULL);
	for (i = 0; i < a7_cfg.pattern_count; i++) {
		mosquitto_free(a7_cfg.patterns[i]);
		a7_cfg.patterns[i] = NULL;
	}
	a7_cfg.pattern_count = 0;
	return rc;
}
