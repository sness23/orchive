"""Screenshot the main pages of a running Orchive server at 1280px width.

usage: uv run python scripts/screenshots.py BASE_URL OUT_DIR [--archived DIR]

--archived DIR renders each matching DIR/<page>.html (raw Wayback HTML, e.g. main_about.html)
against BASE_URL's static files, so old and new markup are compared with the same CSS/images.
"""
import argparse
import pathlib

from playwright.sync_api import sync_playwright

PAGES = ["/", "/recordings/index", "/recordings/year/1985", "/recordings/show/269",
         "/main/about", "/main/tour", "/main/people", "/orchive"]


def slug(path: str) -> str:
    return path.strip("/").replace("/", "_") or "main_index"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("base_url")
    ap.add_argument("out_dir", type=pathlib.Path)
    ap.add_argument("--archived", type=pathlib.Path)
    args = ap.parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    base = args.base_url.rstrip("/")
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        for path in PAGES:
            page.goto(base + path, wait_until="networkidle")
            page.wait_for_timeout(1500)  # let Ruffle draw the annotator
            out = args.out_dir / f"new_{slug(path)}.png"
            page.screenshot(path=str(out), full_page=True)
            print(out)
        if args.archived:
            # Block third-party scripts (analytics) in the archived pages; serve the rest from base.
            page.route("**/*", lambda r: r.abort() if base not in r.request.url
                       and not r.request.url.startswith("data:") else r.continue_())
            for f in sorted(args.archived.glob("*.html")):
                page.goto(base + "/main/press", wait_until="networkidle")  # same-origin document
                page.set_content(f.read_text(errors="replace"), wait_until="networkidle")
                out = args.out_dir / f"old_{f.stem}.png"
                page.screenshot(path=str(out), full_page=True)
                print(out)
        browser.close()


if __name__ == "__main__":
    main()
