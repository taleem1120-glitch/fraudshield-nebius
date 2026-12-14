from io import BytesIO
import json
from unittest import TestCase
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request

from provider import ENDPOINT, MAX_RESPONSE_BYTES, NoRedirect, review


class ProviderTransportTests(TestCase):
    def test_unapproved_routes_are_rejected_before_authorization(self):
        with patch("provider.build_opener") as opener:
            for endpoint in ("file:///tmp/fixture", ENDPOINT.replace("https", "http"),
                             ENDPOINT.replace("nebius.com", "nebius.example"), ENDPOINT + "?x=y"):
                with self.assertRaisesRegex(ValueError, "Unapproved"):
                    review(endpoint, "fixture-credential", {})
            opener.assert_not_called()

    def test_no_redirect(self):
        with self.assertRaises(HTTPError) as error:
            NoRedirect().redirect_request(Request(ENDPOINT), None, 307, "redirect", {},
                                          "https://elsewhere.example/")
        self.assertEqual(error.exception.code, 307)

    def test_accepts_bounded_response_and_rejects_bad_shapes(self):
        valid = json.dumps({"choices":[{"finish_reason":"stop","message":{"content":"review"}}]}).encode()
        with patch("provider.build_opener") as opener:
            opener.return_value.open.return_value = BytesIO(valid)
            self.assertEqual(review(ENDPOINT, "fixture-credential", {}), "review")
            args, kwargs = opener.return_value.open.call_args
            self.assertEqual(args[0].full_url, ENDPOINT)
            self.assertEqual(kwargs["timeout"], 35)
            for raw in (b"{}", b'{"choices":[]}', b"x" * (MAX_RESPONSE_BYTES + 1)):
                opener.return_value.open.return_value = BytesIO(raw)
                with self.assertRaises(ValueError):
                    review(ENDPOINT, "fixture-credential", {})

    def test_incomplete_or_nonreview_responses_cannot_be_marked_verified(self):
        complete = {"finish_reason": "stop", "message": {"content": "fixture review"}}
        choices = [
            [{**complete, "finish_reason": reason}]
            for reason in (None, "length", "content_filter", "tool_calls")
        ] + [
            [{"message": complete["message"]}],
            [{**complete, "message": {"content": "fixture", "refusal": "refused"}}],
            [{**complete, "message": {"content": "fixture", "tool_calls": [{"id": "fixture"}]}}],
            [complete, complete],
        ]
        with patch("provider.build_opener") as opener:
            for item in choices:
                with self.subTest(item=item):
                    opener.return_value.open.return_value = BytesIO(json.dumps({"choices": item}).encode())
                    with self.assertRaises(ValueError):
                        review(ENDPOINT, "fixture-credential", {})
