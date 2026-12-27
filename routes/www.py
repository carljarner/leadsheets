"""www.leadsheets.dk only leads to leadsheets.dk. It used to be the site too,
and a browser keeps what a visitor makes apart for each address. So there may
be songs saved under www, which the site without it can't see.

That's why www doesn't answer with a redirect. It answers with a small page
(www.html), which first copies what this browser has there to the site: it
opens /from-www in a hidden frame and hands it over. The two addresses are the
same site to a browser, so the frame gets the storage the site itself has.
"""

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, Response

from web import page

router = APIRouter()


def _host(request: Request) -> str:
    return request.headers.get("host", "").lower()


def answer(request: Request) -> Response | None:
    """What a page asked for at www gets. None for everything else, which is
    answered as usual: the page's own scripts, and what a page that was opened
    there before this still saves."""
    host = _host(request)
    wants_page = request.method in ("GET", "HEAD") and "text/html" in request.headers.get("accept", "")
    if not host.startswith("www.") or not wants_page:
        return None
    home = f"{request.url.scheme}://{host.removeprefix('www.')}"
    query = f"?{request.url.query}" if request.url.query else ""
    response = page(request, "www.html", home=home, here=f"{home}{request.url.path}{query}")
    response.headers["Cache-Control"] = "no-store"
    return response


@router.get("/from-www", response_class=HTMLResponse)
async def from_www(request: Request):
    www = f"{request.url.scheme}://www.{_host(request)}"
    response = page(request, "from_www.html", www=www)
    # The one page another address may show in a frame.
    response.headers["Content-Security-Policy"] = f"frame-ancestors {www}"
    response.headers["X-Robots-Tag"] = "noindex, nofollow"
    return response
