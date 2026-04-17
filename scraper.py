import os
import time
import random
import uuid
import requests
from pathlib import Path
from playwright.sync_api import sync_playwright
from bs4 import BeautifulSoup
from ebooklib import epub
import argparse

# === Configuration ===
START_URL = "https://m.shuhaige.net/334868/118747504.html"  # Replace with actual first chapter URL
MAX_CHAPTERS = 2
CHUNK_SIZE = 1500  # characters per chunk approx

RAW_CHUNKS_DIR = Path("raw_chunks")
TRANSLATED_CHUNKS_DIR = Path("translated_chunks")
EPUB_OUTPUT = "Translated_Webnovel.epub"
EPUB_TITLE = "Translated Webnovel"
EPUB_AUTHOR = "Unknown"

# === Azure Translator Config ===
AZURE_TRANSLATOR_KEY = os.getenv("AZURE_TRANSLATOR_KEY")
AZURE_TRANSLATOR_ENDPOINT = "https://api.cognitive.microsofttranslator.com"
AZURE_REGION = "eastus"


def translate_text_azure(text, to_lang="en"):
    url = f"{AZURE_TRANSLATOR_ENDPOINT}/translate"
    params = {"api-version": "3.0", "to": to_lang}
    headers = {
        "Ocp-Apim-Subscription-Key": AZURE_TRANSLATOR_KEY,
        "Ocp-Apim-Subscription-Region": AZURE_REGION,
        "Content-type": "application/json",
        "X-ClientTraceId": str(uuid.uuid4()),
    }
    body = [{"text": text}]
    try:
        response = requests.post(url, params=params, headers=headers, json=body)
        response.raise_for_status()
        return response.json()[0]["translations"][0]["text"]
    except Exception as e:
        print(f"Translation failed: {e}")
        return text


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


def load_translated_chunks(base_dir, chapter_num):
    chapter_dir = base_dir / f"chapter_{chapter_num}"
    chunks = []
    if not chapter_dir.exists():
        print(f"Translated directory for chapter {chapter_num} not found: {chapter_dir}")
        return None
    files = sorted(chapter_dir.glob("chunk_*.txt"), key=lambda p: int(p.stem.split("_")[1]))
    for file in files:
        with open(file, "r", encoding="utf-8") as f:
            chunks.append(f.read())
    return chunks


def extract_chapter_title(html):
    soup = BeautifulSoup(html, "html.parser")
    title_tag = soup.find("h1", class_="headline")
    if title_tag:
        return title_tag.get_text(strip=True)
    else:
        # fallback to <title>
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
        # skip unwanted styled text (like font-size:12px)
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

                # Check for "下一页" (next page) button visible and clickable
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
                    # No next page; chapter finished
                    break

            # Save combined chapter text (with title on top)
            full_text = f"{chapter_title}\n\n{chapter_text.strip()}"
            chunks = split_text_by_chars(full_text, CHUNK_SIZE)
            save_chunks(chunks, RAW_CHUNKS_DIR, chapter_num)

            # Try to go to next chapter via "下一章"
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


def auto_translate_chunks(max_chapters):
    for chapter_num in range(1, max_chapters + 1):
        chapter_dir = RAW_CHUNKS_DIR / f"chapter_{chapter_num}"
        if not chapter_dir.exists():
            print(f"Raw chapter not found: {chapter_dir}")
            continue

        output_dir = TRANSLATED_CHUNKS_DIR / f"chapter_{chapter_num}"
        output_dir.mkdir(parents=True, exist_ok=True)

        for chunk_file in sorted(chapter_dir.glob("chunk_*.txt"), key=lambda p: int(p.stem.split("_")[1])):
            with open(chunk_file, "r", encoding="utf-8") as f:
                chinese_text = f.read()
            translated = translate_text_azure(chinese_text)
            with open(output_dir / chunk_file.name, "w", encoding="utf-8") as out:
                out.write(translated)
        print(f"✅ Translated chapter {chapter_num}.")


def build_epub_from_translated(max_chapters, title, author):
    book = epub.EpubBook()
    book.set_identifier("id123456")
    book.set_title(title)
    book.set_language("en")
    book.add_author(author)

    chapters = []
    for chapter_num in range(1, max_chapters + 1):
        translated_chunks = load_translated_chunks(TRANSLATED_CHUNKS_DIR, chapter_num)
        if not translated_chunks:
            print(f"Skipping chapter {chapter_num}, no translated chunks found.")
            continue

        full_text = "\n".join(translated_chunks)
        html_content = "<p>" + "</p><p>".join(full_text.split("\n")) + "</p>"
        chap_title = f"Chapter {chapter_num}"

        chapter = epub.EpubHtml(title=chap_title, file_name=f"chap_{chapter_num}.xhtml", lang="en")
        chapter.content = f"<h1>{chap_title}</h1>{html_content}"
        book.add_item(chapter)
        chapters.append(chapter)

    book.toc = chapters
    book.spine = ["nav"] + chapters
    book.add_item(epub.EpubNcx())
    book.add_item(epub.EpubNav())

    epub.write_epub(EPUB_OUTPUT, book, {})
    print(f"✅ EPUB saved as: {EPUB_OUTPUT}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Webnovel scraper + Azure translator + EPUB builder")
    parser.add_argument("--scrape", action="store_true", help="Scrape chapters and save raw text chunks")
    parser.add_argument("--translate", action="store_true", help="Translate raw chunks using Azure")
    parser.add_argument("--build-epub", action="store_true", help="Build EPUB from translated chunks")
    parser.add_argument("--chapters", type=int, default=MAX_CHAPTERS, help="Number of chapters to process")
    args = parser.parse_args()

    if args.scrape:
        scrape_and_save_chunks(START_URL, args.chapters)
    elif args.translate:
        auto_translate_chunks(args.chapters)
    elif args.build_epub:
        build_epub_from_translated(args.chapters, EPUB_TITLE, EPUB_AUTHOR)
    else:
        print("Please provide --scrape, --translate, or --build-epub argument.")
