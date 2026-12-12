"""Synthetic negative discriminators; not a substitute for runtime evidence."""
import json

from observe_owned import cleanup_ok, delivery_ok, listener


def main():
    fd = {'kind': 'listener', 'tcp': {'address': '127.0.0.1', 'port': 50000, 'inode': '123'}}
    owned = {'fds': [fd], 'children': []}
    other = {'fds': [], 'children': [owned]}
    empty = {'fds': [], 'children': []}
    results = {
        'positive_sanity': listener(owned, 50000) and delivery_ok(5, True, 0, True) and cleanup_ok([], [], []),
        'wrong_socket_owner_rejected': not listener(other, 50000),
        'missing_listener_rejected': not listener(empty, 50000),
        'non_loopback_listener_rejected': not listener({'fds': [fd, {'kind': 'listener', 'tcp': {'address': '0.0.0.0', 'port': 50001}}], 'children': []}, 50000),
        'short_window_rejected': not delivery_ok(4.999, True, 0, True),
        'missing_rightful_delivery_rejected': not delivery_ok(5, False, 0, True),
        'unauthorized_delivery_rejected': not delivery_ok(5, True, 1, True),
        'disconnected_client_rejected': not delivery_ok(5, True, 0, False),
        'surviving_child_rejected': not cleanup_ok([123], [], []),
        'surviving_descriptor_rejected': not cleanup_ok([], ['pipe:[123]'], []),
    }
    print(json.dumps(results, indent=2))
    return 0 if all(results.values()) else 1


if __name__ == '__main__':
    raise SystemExit(main())
