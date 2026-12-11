/* Controlled property API failures: not an observed allocation failure.
 * Includes the actual adapter so the actual static transformation is exercised.
 * The original property list remains broker-owned on any failed callback. */
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "mosquitto.h"
#include "mosquitto_broker.h"
#include "mosquitto_plugin.h"
#include "mqtt_protocol.h"

static int fault_at, calls, cleanup_calls;
static int probe_add_int32(mosquitto_property **p, int id, uint32_t value);
static int probe_add_pair(mosquitto_property **p, int id, const char *key, const char *value);
static void probe_free(mosquitto_property **p);
#define mosquitto_property_add_int32 probe_add_int32
#define mosquitto_property_add_string_pair probe_add_pair
#define mosquitto_property_free_all probe_free
#include "../plugin/a7_identity_forward.c"
#undef mosquitto_property_add_int32
#undef mosquitto_property_add_string_pair
#undef mosquitto_property_free_all

void mosquitto_log_printf(int level, const char *fmt, ...) { (void)level; (void)fmt; }
static int probe_add_int32(mosquitto_property **p, int id, uint32_t value)
{
    if (++calls == fault_at) return MOSQ_ERR_NOMEM;
    return mosquitto_property_add_int32(p, id, value);
}
static int probe_add_pair(mosquitto_property **p, int id, const char *key, const char *value)
{
    if (++calls == fault_at) return MOSQ_ERR_NOMEM;
    return mosquitto_property_add_string_pair(p, id, key, value);
}
static void probe_free(mosquitto_property **p)
{
    ++cleanup_calls;
    mosquitto_property_free_all(p);
}

int main(void)
{
    for (int n = 1; n <= 6; ++n) {
        mosquitto_property *original = NULL;
        struct mosquitto_evt_message event = {0};
        uint32_t expiry = 0;
        assert(mosquitto_property_add_int32(&original, MQTT_PROP_MESSAGE_EXPIRY_INTERVAL, 27) == MOSQ_ERR_SUCCESS);
        event.topic = "a7/v1/tenant/node/telemetry";
        event.properties = original;
        calls = 0; cleanup_calls = 0; fault_at = n;
        assert(a7_add_trusted_properties(&event, "principal", "client") == MOSQ_ERR_NOMEM);
        assert(calls == n && cleanup_calls == 1 && event.properties == original);
        assert(mosquitto_property_read_int32(original, MQTT_PROP_MESSAGE_EXPIRY_INTERVAL, &expiry, false));
        assert(expiry == 27);
        mosquitto_property_free_all(&original);
    }
    mosquitto_property *original = NULL;
    struct mosquitto_evt_message event = {0};
    uint32_t expiry = 0;
    assert(mosquitto_property_add_int32(&original, MQTT_PROP_MESSAGE_EXPIRY_INTERVAL, 27) == MOSQ_ERR_SUCCESS);
    event.topic = "a7/v1/tenant/node/telemetry";
    event.properties = original;
    calls = 0; cleanup_calls = 0; fault_at = 0;
    assert(a7_add_trusted_properties(&event, "principal", "client") == MOSQ_ERR_SUCCESS);
    assert(calls == 6 && cleanup_calls == 0 && event.properties != original);
    assert(mosquitto_property_read_int32(event.properties, MQTT_PROP_MESSAGE_EXPIRY_INTERVAL, &expiry, false));
    assert(expiry == 27);
    mosquitto_property_free_all(&event.properties);
    mosquitto_property_free_all(&original);
    puts("six injected property failures preserved the broker-owned list; replacement succeeds with expiry");
    return 0;
}
