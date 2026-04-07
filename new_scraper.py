import os
import time
import random
import uuid
import requests
import zipfile
from pathlib import Path
from playwright.sync_api import sync_playwright
from bs4 import BeautifulSoup
import argparse

# === Configuration ===
START_URL = "https://m.shuhaige.net/334868/118747504.html"  # Replace with actual first chapter URL
MAX_CHAPTERS = 2
CHUNK_SIZE = 1500  # characters per chunk approx

RAW_CHUNKS_DIR = Path("raw_chunks")
MOBILE_HTML_DIR = Path("mobile_html")


def split_text_by_chars(text, chunk_size=CHUNK_SIZE):
    return [text[i:i + chunk_size] for i in range(0, len(text), chunk_size)]


def save_chunks(chunks, base_dir, chapter_num):
    chapter_dir = base_dir / f"chapter_{chapter_num}"
    chapter_dir.mkdir(parents=True, exist_ok=True)
    for i, chunk in enumerate(chunks, 1):
        path = chapter_dir / f"chunk_{i}.txt"
        with open(path, "w", encoding="utf-8") as f:
            f.write(chunk)
    print(f"Saved {len(chunks)} chunks for chapter {chapter_num} in {chapter_dir}")


def extract_chapter_title(html):
    soup = BeautifulSoup(html, "html.parser")
    title_tag = soup.find("h1", class_="headline")
    if title_tag:
        return title_tag.get_text(strip=True)
    else:
        title_tag = soup.title
        return title_tag.get_text(strip=True) if title_tag else "Unknown Title"


def extract_chapter_content(html):
    soup = BeautifulSoup(html, "html.parser")
    content_div = soup.find("div", class_="content")
    if not content_div:
        print("Warning: content div not found!")
        return ""
    paragraphs = content_div.find_all("p")
    filtered_paragraphs = []
    for p in paragraphs:
        if p.has_attr("style") and "font-size:12px" in p["style"]:
            continue
        text = p.get_text(strip=True)
        if text:
            filtered_paragraphs.append(text)
    return "\n".join(filtered_paragraphs)


def scrape_and_save_chunks(start_url, max_chapters):
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        page.goto(start_url, wait_until="networkidle")

        for chapter_num in range(1, max_chapters + 1):
            print(f"\n=== Scraping Chapter {chapter_num} ===")
            chapter_title = None
            chapter_text = ""

            while True:
                page.wait_for_timeout(2000)
                html = page.content()

                if chapter_title is None:
                    chapter_title = extract_chapter_title(html)
                    print(f"Chapter title: {chapter_title}")

                page_content = extract_chapter_content(html)
                chapter_text += page_content + "\n"

                next_page_buttons = page.locator('a:has-text("下一页")')
                next_page_count = next_page_buttons.count()
                next_page_clicked = False
                for i in range(next_page_count):
                    btn = next_page_buttons.nth(i)
                    if btn.is_visible():
                        print("Clicking next page...")
                        btn.click()
                        page.wait_for_load_state("networkidle")
                        time.sleep(random.uniform(2, 3))
                        next_page_clicked = True
                        break

                if not next_page_clicked:
                    break

            full_text = f"{chapter_title}\n\n{chapter_text.strip()}"
            chunks = split_text_by_chars(full_text, CHUNK_SIZE)
            save_chunks(chunks, RAW_CHUNKS_DIR, chapter_num)
            export_chapter_html(chapter_title, full_text, chapter_num, max_chapters)

            next_chapter_buttons = page.locator('a:has-text("下一章")')
            next_chapter_count = next_chapter_buttons.count()
            next_chapter_clicked = False
            for i in range(next_chapter_count):
                btn = next_chapter_buttons.nth(i)
                if btn.is_visible():
                    print("Clicking next chapter...")
                    btn.click()
                    page.wait_for_load_state("networkidle")
                    time.sleep(random.uniform(2, 3))
                    next_chapter_clicked = True
                    break

            if not next_chapter_clicked:
                print("No visible next chapter link found. Finished scraping.")
                break

        browser.close()
        export_index_html(max_chapters)
        zip_mobile_html()


def export_chapter_html(title, full_text, chapter_num, total_chapters):
    MOBILE_HTML_DIR.mkdir(parents=True, exist_ok=True)
    paragraphs = full_text.strip().split("\n")
    content_html = "".join(f"<p>{p.strip()}</p>" for p in paragraphs if p.strip())

    nav_html = "<div style='margin-top:2em;'>"
    if chapter_num > 1:
        nav_html += f"<a href='chapter_{chapter_num - 1}.html'>← Previous</a>"
    if 1 < chapter_num < total_chapters:
        nav_html += " | "
    if chapter_num < total_chapters:
        nav_html += f"<a href='chapter_{chapter_num + 1}.html'>Next →</a>"
    nav_html += "</div>"

    html = f"""
    <html lang=\"zh\">
    <head>
        <meta charset=\"UTF-8\">
        <title>{title}</title>
        <style>
            body {{ font-family: sans-serif; padding: 1em; line-height: 1.6; font-size: 22px; }}
            h1 {{ text-align: center; }}
            p {{ margin-bottom: 1em; }}
            a {{ text-decoration: none; color: blue; }}
        </style>
    </head>
    <body>
        <h1>{title}</h1>
        {content_html}
        {nav_html}
    </body>
    </html>
    """
    output_file = MOBILE_HTML_DIR / f"chapter_{chapter_num}.html"
    with open(output_file, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"✅ Exported HTML for Chapter {chapter_num}: {output_file}")


def export_index_html(total_chapters):
    MOBILE_HTML_DIR.mkdir(parents=True, exist_ok=True)
    links_html = "".join(
        f"<li><a href='chapter_{i}.html'>Chapter {i}</a></li>" for i in range(1, total_chapters + 1)
    )
    html = f"""
    <html lang=\"en\">
    <head>
        <meta charset=\"UTF-8\">
        <title>Webnovel Chapters</title>
        <style>
            body {{ font-family: sans-serif; padding: 2em; }}
            ul {{ line-height: 1.8; }}
            a {{ text-decoration: none; color: blue; }}
        </style>
    </head>
    <body>
        <h1>Chapter List</h1>
        <ul>
            {links_html}
        </ul>
    </body>
    </html>
    """
    index_path = MOBILE_HTML_DIR / "index.html"
    with open(index_path, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"📖 Exported chapter index: {index_path}")


def zip_mobile_html():
    zip_path = MOBILE_HTML_DIR.with_suffix(".zip")
    with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
        for root, dirs, files in os.walk(MOBILE_HTML_DIR):
            for file in files:
                filepath = Path(root) / file
                arcname = filepath.relative_to(MOBILE_HTML_DIR.parent)
                zipf.write(filepath, arcname)
    print(f"📦 Zipped HTML folder to: {zip_path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Webnovel scraper + mobile HTML exporter")
    parser.add_argument("--scrape", action="store_true", help="Scrape chapters and export raw + mobile HTML")
    parser.add_argument("--chapters", type=int, default=MAX_CHAPTERS, help="Number of chapters to process")
    args = parser.parse_args()

    if args.scrape:
        scrape_and_save_chunks(START_URL, args.chapters)
    else:
        print("Please provide --scrape to start scraping and exporting HTML.")
