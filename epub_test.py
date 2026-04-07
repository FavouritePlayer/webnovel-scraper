from ebooklib import epub

book = epub.EpubBook()
book.set_title('Test Book')
book.set_language('en')
book.add_author('Author')

chapter = epub.EpubHtml(title='Test Chapter', file_name='chap.xhtml', lang='en')
chapter.content = '<h1>Test Chapter</h1><p>This is test content.</p>'
book.add_item(chapter)

book.toc = [chapter]
book.spine = ['nav', chapter]
book.add_item(epub.EpubNcx())
book.add_item(epub.EpubNav())

epub.write_epub('test_book.epub', book)
print("EPUB created!")
