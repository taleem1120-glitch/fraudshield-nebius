"""Bounded Nebius inference transport for the synthetic prototype."""
import json
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

ENDPOINT = "https://api.tokenfactory.us-central1.nebius.com/v1/chat/completions"
MAX_RESPONSE_BYTES = 64 * 1024


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise HTTPError(req.full_url, code, "Provider redirect refused", headers, fp)


def review(endpoint, token, payload):
    url = urlsplit(endpoint)
    if endpoint != ENDPOINT or url.scheme != "https":
        raise ValueError("Unapproved inference endpoint")
    request = Request(ENDPOINT, data=json.dumps(payload).encode("utf-8"), method="POST",
                      headers={"Content-Type": "application/json", "Authorization": "Bearer " + token})
    with build_opener(NoRedirect()).open(request, timeout=35) as response:
        raw = response.read(MAX_RESPONSE_BYTES + 1)
    if len(raw) > MAX_RESPONSE_BYTES:
        raise ValueError("Inference response exceeded the size limit")
    document = json.loads(raw)
    try:
        content = document["choices"][0]["message"]["content"]
    except (TypeError, KeyError, IndexError) as error:
        raise ValueError("Invalid inference response shape") from error
    if not isinstance(content, str) or not content.strip():
        raise ValueError("Invalid inference response content")
    return content
