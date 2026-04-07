from playwright.sync_api import sync_playwright
from bs4 import BeautifulSoup
from ebooklib import epub
import time
import random

# === CONFIGURATION ===
START_URL = "https://m.630read.com/shu/444123/162555816.html"  # Replace with the actual first chapter URL
MAX_CHAPTERS = 3
EPUB_TITLE = "My Web Novel"
EPUB_AUTHOR = "Unknown Author"

def extract_chapter_text(html):
    soup = BeautifulSoup(html, "html.parser")
    paragraphs = soup.find_all("p")
    return "\n".join(p.get_text(strip=True) for p in paragraphs if p.get_text(strip=True))

def build_epub_from_novel(start_url, max_chapters, epub_title, epub_author):
    book = epub.EpubBook()
    book.set_identifier("id123456")
    book.set_title(epub_title)
    book.set_language("zh")
    book.add_author(epub_author)

    chapters = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        page.goto(start_url, wait_until="networkidle")

        for i in range(max_chapters):
            print(f"Scraping Chapter {i + 1}...")
            page.wait_for_timeout(2000)

            html = page.content()
            soup = BeautifulSoup(html, "html.parser")
            title_tag = soup.find("h3") or soup.find("h1") or soup.find("h2") or soup.title
            title = title_tag.get_text(strip=True) if title_tag else f"Chapter {i + 1}"
            content = extract_chapter_text(html)
            html_paragraphs = "</p><p>".join(content.split("\n"))

            chapter = epub.EpubHtml(title=title, file_name=f'chap_{i + 1}.xhtml', lang='zh')
            chapter.content = f'<h1>{title}</h1><p>{html_paragraphs}</p>'
            book.add_item(chapter)
            chapters.append(chapter)

            try:
                next_buttons = page.locator('a:has-text("下一章")')
                count = next_buttons.count()
                clicked = False
                for j in range(count):
                    btn = next_buttons.nth(j)
                    if btn.is_visible():
                        btn.click()
                        clicked = True
                        time.sleep(random.uniform(2, 3))
                        page.wait_for_load_state("networkidle")
                        break
                if not clicked:
                    print("No visible next chapter link found.")
                    break
            except Exception as e:
                print(f"Error navigating to next chapter: {e}")
                break

        browser.close()

    book.toc = chapters
    book.spine = ["nav"] + chapters
    book.add_item(epub.EpubNcx())
    book.add_item(epub.EpubNav())
    epub.write_epub(f"{epub_title}.epub", book, {})

    print(f"✅ EPUB saved as: {epub_title}.epub")

# === RUN ===
if __name__ == "__main__":
    build_epub_from_novel(START_URL, MAX_CHAPTERS, EPUB_TITLE, EPUB_AUTHOR)
