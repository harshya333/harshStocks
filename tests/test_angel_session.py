"""Angel session reuse: JWT "exp" decides how long a login is reused (fake tokens, no network)."""
import base64
import json
import time
import types
import unittest
from unittest import mock

from ml_pipeline import angel_client as ac


def fake_jwt(exp):
    def b64(d):
        return base64.urlsafe_b64encode(json.dumps(d).encode()).decode().rstrip("=")
    body = {"username": "X"} if exp is None else {"username": "X", "exp": exp}
    return f"{b64({'alg': 'HS512'})}.{b64(body)}.sig"


class SessionExpiry(unittest.TestCase):
    def test_reads_exp(self):
        self.assertEqual(ac.jwt_exp(fake_jwt(1800000000)), 1800000000.0)
        self.assertEqual(ac.jwt_exp("Bearer " + fake_jwt(1800000000)), 1800000000.0)

    def test_unreadable_falls_back(self):
        now = 1_000_000.0
        for tok in (None, "", "garbage", fake_jwt(None)):
            self.assertEqual(ac.session_expiry(tok, now), now + ac.FALLBACK_SESSION_SEC)

    def test_refresh_margin_and_cap(self):
        now = 1_000_000.0
        self.assertEqual(ac.session_expiry(fake_jwt(now + 8 * 3600), now), now + 8 * 3600 - ac.REFRESH_MARGIN_SEC)
        self.assertEqual(ac.session_expiry(fake_jwt(now + 72 * 3600), now), now + ac.MAX_SESSION_SEC)
        # already inside the margin (or expired) -> short fallback, never a stale long reuse
        self.assertEqual(ac.session_expiry(fake_jwt(now + 600), now), now + ac.FALLBACK_SESSION_SEC)
        self.assertEqual(ac.session_expiry(fake_jwt(now - 10), now), now + ac.FALLBACK_SESSION_SEC)

    def test_token_error_detection(self):
        r = lambda code, text: types.SimpleNamespace(status_code=code, text=text)
        self.assertTrue(ac.is_token_error(r(401, "")))
        self.assertTrue(ac.is_token_error(r(200, '{"message":"Invalid Token","errorCode":"AG8001","status":false}')))
        self.assertTrue(ac.is_token_error(r(403, '{"errorCode":"AG8002"}')))
        self.assertFalse(ac.is_token_error(r(200, '{"status":true,"data":[[1,2,3]]}')))
        self.assertFalse(ac.is_token_error(r(403, "exceeding access rate")))


class LoginReuse(unittest.TestCase):
    def _client_with_login(self, exp):
        c = ac.AngelClient()
        resp = mock.Mock()
        resp.json.return_value = {"status": True, "data": {"jwtToken": "Bearer " + fake_jwt(exp),
                                                           "feedToken": "f", "refreshToken": "r"}}
        return c, resp

    def test_one_login_reused(self):
        c, resp = self._client_with_login(time.time() + 20 * 3600)
        with mock.patch.object(ac.requests, "post", return_value=resp) as post, \
             mock.patch.object(ac.pyotp, "TOTP") as totp:
            totp.return_value.now.return_value = "000000"
            for _ in range(50):
                self.assertTrue(c.ensure_token())
            self.assertEqual(post.call_count, 1)
            c.jwt_token = None                       # a caller saw a token error
            self.assertTrue(c.ensure_token())
            self.assertEqual(post.call_count, 2)
            c.login_day = "2000-01-01"               # new calendar day -> fresh login
            self.assertTrue(c.ensure_token())
            self.assertEqual(post.call_count, 3)


if __name__ == "__main__":
    unittest.main()
