# -*- coding: utf-8 -*-
"""课程表驱动签到回归测试：当前课程 -> getStuSignInList -> 签到任务。"""
import os
import sys
import unittest
from datetime import datetime, timedelta
from unittest import mock

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UTIL_DIR = os.path.join(BASE_DIR, "bot-utility")
for _p in (BASE_DIR, UTIL_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import ginkgostu as ginkgo  # noqa: E402


def _session(day="20261126", begin="09:55", end="11:30", week_time_id=2134383,
             course_no="25363872", course_seq="02", name="金融学"):
    start = datetime.strptime("%s %s" % (day, begin), "%Y%m%d %H:%M").replace(tzinfo=ginkgo.TZ8)
    finish = datetime.strptime("%s %s" % (day, end), "%Y%m%d %H:%M").replace(tzinfo=ginkgo.TZ8)
    return {
        "date": day, "courseNo": course_no, "courseSeq": course_seq,
        "weekTimeId": week_time_id, "courseName": name,
        "beginTime": begin, "endTime": end,
        "start_at": start.timestamp(), "end_at": finish.timestamp(),
    }


def _activity(activity_id=70703, signin_type=1, start=None, end=None,
              sign_time="", del_status=0):
    return {
        "id": activity_id, "title": "十三周签到", "type": signin_type,
        "startTime": start.strftime("%Y-%m-%d %H:%M:%S") if start else "2026-11-26 09:51:36",
        "endTime": end.strftime("%Y-%m-%d %H:%M:%S") if end else "2026-11-26 09:54:54",
        "signTime": sign_time, "delStatus": del_status,
    }


class GinkgoScheduleParsingTest(unittest.TestCase):
    def setUp(self):
        ginkgo._schedule_cache.clear()

    def test_normalize_session_and_time_window(self):
        session = ginkgo._normalize_schedule_session(
            {"date": "20261126"},
            {"weekTimeId": "2134383", "courseNo": "25363872", "courseSeq": "02",
             "courseId": "54572", "courseName": "金融学", "beginTime": "09:55",
             "endTime": "11:30", "section": "3"})
        self.assertEqual(session["weekTimeId"], 2134383)
        self.assertEqual(session["courseNo"], "25363872")
        at_1000 = datetime(2026, 11, 26, 10, 0, tzinfo=ginkgo.TZ8)
        at_0920 = datetime(2026, 11, 26, 9, 20, tzinfo=ginkgo.TZ8)
        self.assertEqual(ginkgo.sessions_at([session], at_1000), [session])
        self.assertEqual(ginkgo.sessions_at([session], at_0920), [])

    def test_activity_item_builds_existing_signer_url(self):
        session = _session()
        item = ginkgo.activity_item(_activity(), session)
        self.assertEqual(item["signin_activity_key"], "S70703")
        self.assertEqual(item["signin_type"], 1)
        self.assertEqual(item["signin_type_name"], "数字码签到")
        self.assertEqual(
            item["link"],
            "https://ginkgostu.dufe.edu.cn/course/detail/25363872/02/2134383/signin/70703/1")
        route = ginkgo.parse_course_url(item["link"])
        self.assertEqual(route["signInId"], "70703")
        self.assertEqual(route["weekTimeId"], "2134383")
        self.assertIsNone(ginkgo.activity_item(_activity(activity_id="bad"), session))

    def test_receipt_distinguishes_course_from_activity_title(self):
        session = _session(course_no="35360542", week_time_id=2138439, name="公司金融")
        item = ginkgo.activity_item(_activity(activity_id=71521), session)
        item["title"] = "15"
        text = ginkgo.receipt_text(item, True, "签到成功",
                                   {"signInCode": "2088"}, 1, "auto")
        self.assertIn("课程：公司金融", text)
        self.assertIn("活动标题：15", text)
        self.assertNotIn("课程：15", text)

    def test_activity_state_filters(self):
        session = _session()
        now = datetime(2026, 11, 26, 9, 30, tzinfo=ginkgo.TZ8)
        active = _activity(start=now - timedelta(minutes=1), end=now + timedelta(minutes=1))
        self.assertEqual(ginkgo.activity_state(active, session, now), "active")
        self.assertEqual(ginkgo.activity_state(
            _activity(start=now + timedelta(minutes=1), end=now + timedelta(minutes=2)),
            session, now), "future")
        self.assertEqual(ginkgo.activity_state(
            _activity(start=now - timedelta(minutes=2), end=now - timedelta(minutes=1)),
            session, now), "ended")
        status_ended = _activity(start=now - timedelta(minutes=1),
                                 end=now + timedelta(minutes=1))
        status_ended["signStatus"] = "3"
        self.assertEqual(ginkgo.activity_state(status_ended, session, now), "ended")
        self.assertEqual(ginkgo.activity_state(
            _activity(start=now - timedelta(minutes=1), end=now + timedelta(minutes=1),
                      sign_time="2026-11-26 09:29:00"), session, now), "signed")
        self.assertEqual(ginkgo.activity_state(
            _activity(start=now - timedelta(minutes=1), end=now + timedelta(minutes=1),
                      del_status=1), session, now), "deleted")
        self.assertEqual(ginkgo.activity_state(
            _activity(start=now - timedelta(minutes=1), end=now + timedelta(minutes=1),
                      signin_type=0), session, now), "unsupported")

    def test_get_schedule_caches_term_and_week(self):
        session = _session()
        with mock.patch.object(ginkgo, "fetch_current_term",
                               return_value={"theWeek": "13"}) as term, \
                mock.patch.object(ginkgo, "fetch_week_sessions",
                                  return_value=[session]) as week:
            now = datetime(2026, 11, 26, 10, 0, tzinfo=ginkgo.TZ8)
            first = ginkgo.get_schedule(object(), "2025000001", now)
            second = ginkgo.get_schedule(object(), "2025000001", now)
        self.assertEqual(first["sessions"], [session])
        self.assertEqual(second["sessions"], [session])
        self.assertEqual(term.call_count, 1)
        self.assertEqual(week.call_count, 1)

    def test_fetch_activities_uses_form_encoding(self):
        with mock.patch.object(ginkgo, "_call", return_value={"data": None}) as call:
            self.assertEqual(ginkgo.fetch_signin_activities(object(), 2134383), [])
        args, kwargs = call.call_args
        self.assertEqual(args[1:3], ("POST", "/student/signIn/getStuSignInList"))
        self.assertEqual(kwargs["body"], {"weekTimeId": "2134383"})
        self.assertTrue(kwargs["form"])


class GinkgoSchedulePollingTest(unittest.TestCase):
    ACCOUNT = "2025000002"

    def _state(self):
        return {"account": self.ACCOUNT, "_generation": "g",
                "auto_sign_in": True, "notice_push": False,
                "password": "secret", "signin_jobs": {}}

    def test_auto_poll_uses_only_current_schedule(self):
        now = datetime(2026, 11, 26, 10, 0, tzinfo=ginkgo.TZ8)
        session = _session()
        activity = _activity(start=now - timedelta(minutes=1), end=now + timedelta(minutes=1))
        state = self._state()

        def mutate(_account, fn, _generation=None):
            fn(state)
            return state

        with mock.patch.object(ginkgo, "_load_account", return_value=state), \
                mock.patch.object(ginkgo, "get_session", return_value=object()), \
                mock.patch.object(ginkgo, "get_schedule",
                                  return_value={"sessions": [session]}), \
                mock.patch.object(ginkgo, "fetch_signin_activities",
                                  return_value=[activity]) as activities, \
                mock.patch.object(ginkgo, "fetch_all") as messages, \
                mock.patch.object(ginkgo, "_mutate_account", side_effect=mutate):
            count = ginkgo._poll_schedule_signins(self.ACCOUNT, now)
        self.assertEqual(count, 1)
        activities.assert_called_once_with(mock.ANY, 2134383, self.ACCOUNT, "金融学")
        messages.assert_not_called()
        self.assertIn("S70703", state["signin_jobs"])
        self.assertEqual(state["signin_jobs"]["S70703"]["source"], "auto")

    def test_auto_poll_skips_without_current_course(self):
        now = datetime(2026, 11, 26, 9, 0, tzinfo=ginkgo.TZ8)
        session = _session()
        state = self._state()
        with mock.patch.object(ginkgo, "_load_account", return_value=state), \
                mock.patch.object(ginkgo, "get_session", return_value=object()), \
                mock.patch.object(ginkgo, "get_schedule",
                                  return_value={"sessions": [session]}), \
                mock.patch.object(ginkgo, "fetch_signin_activities") as activities, \
                mock.patch.object(ginkgo, "fetch_all") as messages:
            count = ginkgo._poll_schedule_signins(self.ACCOUNT, now)
        self.assertEqual(count, 0)
        activities.assert_not_called()
        messages.assert_not_called()

    def test_auto_poll_skips_signed_and_ended(self):
        now = datetime(2026, 11, 26, 10, 0, tzinfo=ginkgo.TZ8)
        session = _session()
        state = self._state()
        activities = [
            _activity(activity_id=1, start=now - timedelta(minutes=1),
                      end=now + timedelta(minutes=1), sign_time="2026-11-26 09:59:00"),
            _activity(activity_id=2, start=now - timedelta(minutes=5),
                      end=now - timedelta(minutes=1)),
        ]

        def mutate(_account, fn, _generation=None):
            fn(state)
            return state

        with mock.patch.object(ginkgo, "_load_account", return_value=state), \
                mock.patch.object(ginkgo, "get_session", return_value=object()), \
                mock.patch.object(ginkgo, "get_schedule",
                                  return_value={"sessions": [session]}), \
                mock.patch.object(ginkgo, "fetch_signin_activities",
                                  return_value=activities), \
                mock.patch.object(ginkgo, "_mutate_account", side_effect=mutate):
            count = ginkgo._poll_schedule_signins(self.ACCOUNT, now)
        self.assertEqual(count, 0)
        self.assertEqual(state["signin_jobs"], {})

    def test_auto_poll_notifies_unsupported_type_once(self):
        now = datetime(2026, 11, 26, 10, 0, tzinfo=ginkgo.TZ8)
        session = _session()
        activity = _activity(signin_type=0, start=now - timedelta(minutes=1),
                             end=now + timedelta(minutes=1))
        state = self._state()

        def mutate(_account, fn, _generation=None):
            fn(state)
            return state

        with mock.patch.object(ginkgo, "_load_account", return_value=state), \
                mock.patch.object(ginkgo, "get_session", return_value=object()), \
                mock.patch.object(ginkgo, "get_schedule",
                                  return_value={"sessions": [session]}), \
                mock.patch.object(ginkgo, "fetch_signin_activities",
                                  return_value=[activity]), \
                mock.patch.object(ginkgo, "_mutate_account", side_effect=mutate):
            first = ginkgo._poll_schedule_signins(self.ACCOUNT, now)
            second = ginkgo._poll_schedule_signins(self.ACCOUNT, now)
        self.assertEqual(first, 1)
        self.assertEqual(second, 1)
        self.assertEqual(state["signin_jobs"], {})
        keys = [k for k in state["outbox"] if k.startswith("control:signin-unsupported:")]
        self.assertEqual(len(keys), 1)

    def test_manual_prefers_current_then_falls_back(self):
        now = datetime(2026, 11, 26, 10, 10, tzinfo=ginkgo.TZ8)
        current = _session(week_time_id=1)
        older = _session(begin="08:00", end="09:35", week_time_id=2)
        activity = _activity(start=now - timedelta(minutes=1), end=now + timedelta(minutes=1))

        with mock.patch.object(ginkgo, "get_schedule",
                               return_value={"sessions": [current, older]}), \
                mock.patch.object(ginkgo, "fetch_signin_activities",
                                  side_effect=lambda sess, wid, *_: [] if wid == 1 else [activity]) as fetch:
            item, raw, chosen = ginkgo.find_manual_signin(object(), self.ACCOUNT, now)
        self.assertIsNone(item)
        self.assertEqual(fetch.call_args_list[0].args[1], 1)

        later = datetime(2026, 11, 26, 12, 30, tzinfo=ginkgo.TZ8)
        with mock.patch.object(ginkgo, "get_schedule",
                               return_value={"sessions": [current, older]}), \
                mock.patch.object(ginkgo, "fetch_signin_activities",
                                  side_effect=lambda sess, wid, *_: [activity] if wid == 2 else []):
            item, raw, chosen = ginkgo.find_manual_signin(object(), self.ACCOUNT, later)
        self.assertIsNotNone(item)
        self.assertEqual(chosen["weekTimeId"], 2)

    def test_manual_prefers_active_across_overlapping_sessions(self):
        now = datetime(2026, 11, 26, 10, 0, tzinfo=ginkgo.TZ8)
        first = _session(begin="09:00", end="10:30", week_time_id=1)
        second = _session(begin="09:55", end="11:30", week_time_id=2)
        ended = _activity(activity_id=1, start=now - timedelta(minutes=50),
                          end=now - timedelta(minutes=40))
        active = _activity(activity_id=2, start=now - timedelta(minutes=1),
                           end=now + timedelta(minutes=1))
        with mock.patch.object(ginkgo, "get_schedule",
                               return_value={"sessions": [first, second]}), \
                mock.patch.object(ginkgo, "fetch_signin_activities",
                                  side_effect=lambda sess, wid, *_: [ended] if wid == 1 else [active]):
            item, raw, chosen = ginkgo.find_manual_signin(object(), self.ACCOUNT, now)
        self.assertIsNotNone(item)
        self.assertEqual(item["key"], "S2")
        self.assertEqual(chosen["weekTimeId"], 2)

    def test_discover_no_longer_creates_signin_jobs(self):
        data = {"auto_sign_in": True, "notice_push": False}
        item = {"kind": "busi", "key": "B1", "text": "你收到签到",
                "signin_activity_key": "S70703"}
        ginkgo.discover(data, [item], lambda row: "n", now=1)
        self.assertEqual(data.get("signin_jobs", {}), {})
        self.assertEqual(data.get("seen_keys"), [])

    def test_schedule_poll_interval_constant(self):
        self.assertEqual(ginkgo.SIGNIN_POLL_SECONDS, 10)
        self.assertEqual(ginkgo.SIGNIN_PRE_MARGIN, 30 * 60)
        self.assertEqual(ginkgo.SIGNIN_POST_MARGIN, 30 * 60)


if __name__ == "__main__":
    unittest.main(verbosity=2)
