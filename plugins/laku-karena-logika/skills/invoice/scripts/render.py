#!/usr/bin/env python3
"""Render invoice.html → PDF A4 tanpa header/footer.

  python3 render.py <invoice.html> <out.pdf>
"""
import pathlib, sys
from playwright.sync_api import sync_playwright

src, out = pathlib.Path(sys.argv[1]).resolve(), sys.argv[2]
with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page()
    pg.goto(src.as_uri())
    pg.wait_for_timeout(500)
    pg.pdf(path=out, format="A4", print_background=True, prefer_css_page_size=True)
    b.close()
