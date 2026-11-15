"""Live room session lifecycle: duplicate suppression, unpublish and stale expiry."""
import queue
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

BASE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(BASE / "bot-utility"), str(BASE)]
import live_monitor


class LiveSessionLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.client = live_monitor.app.test_client()
        self.records = {"follows": {"42": [{
            "chat_type": "group", "chat_id": 7, "channel": "qq", "site": "1",
        }]}}
        self.sessions = patch.object(live_monitor, "_live_sessions", {})
        self.load = patch.object(live_monitor, "_load_records", return_value=self.records)
        self.notifications = patch.object(live_monitor, "notification_queue", queue.Queue())
        self.sessions.start()
        self.load.start()
        self.notifications.start()

    def tearDown(self):
        self.notifications.stop()
        self.load.stop()
        self.sessions.stop()

    def notify(self, **payload):
        return self.client.post(
            "/internal/notify", json=payload,
            environ_base={"REMOTE_ADDR": "127.0.0.1"})

    def test_unpublish_clears_session_and_rearms_notification(self):
        self.assertEqual(self.notify(room_id="42", site="1").status_code, 200)
        self.assertEqual(self.notify(room_id="42", site="1").status_code, 200)
        self.assertEqual(live_monitor.notification_queue.qsize(), 1)

        self.assertEqual(self.notify(
            room_id="42", site="1", action="unpublish").status_code, 200)
        self.assertEqual(self.notify(room_id="42", site="1").status_code, 200)
        self.assertEqual(live_monitor.notification_queue.qsize(), 2)

    def test_missing_unpublish_expires_instead_of_suppressing_forever(self):
        with patch.object(live_monitor.time, "time", return_value=1000.0):
            self.notify(room_id="42", site="1")
        with patch.object(live_monitor.time, "time",
                          return_value=1000.0 + live_monitor.LIVE_SESSION_MAX_SECONDS + 1):
            self.notify(room_id="42", site="1")
        self.assertEqual(live_monitor.notification_queue.qsize(), 2)

    def test_nonlocal_internal_notify_is_rejected(self):
        response = self.client.post(
            "/internal/notify", json={"room_id": "42", "site": "1"},
            environ_base={"REMOTE_ADDR": "203.0.113.1"})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(live_monitor.notification_queue.qsize(), 0)


if __name__ == "__main__":
    unittest.main()
