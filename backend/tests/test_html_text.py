from app.html_text import html_to_markdown


def test_headings_paragraphs_and_lists_become_markdown():
    html = "<html><head><title>T</title></head><body><h2>Rating</h2><p>Reaffirmed <b>AA+</b></p><ul><li>one</li><li>two</li></ul></body></html>"
    text = html_to_markdown(html, "https://x.test/p")
    assert text.splitlines()[0] == "# T"
    assert "Source: https://x.test/p" in text and "## Rating" in text and "Reaffirmed AA+" in text
    assert "- one" in text and "- two" in text


def test_a_table_becomes_a_markdown_table():
    html = "<body><table><tr><th>Instrument</th><th>Rating</th></tr><tr><td>Term loan</td><td>AA+ | Stable</td></tr></table></body>"
    lines = html_to_markdown(html).splitlines()
    assert "| Instrument | Rating |" in lines and "|---|---|" in lines and "| Term loan | AA+ / Stable |" in lines


def test_scripts_menus_and_forms_are_dropped():
    html = "<body><nav>Home About</nav><script>var x = 1;</script><style>p{}</style><form>Search</form><p>Only this</p><footer>Copyright</footer></body>"
    assert html_to_markdown(html).strip() == "Only this"


def test_text_in_divs_is_kept_in_order():
    html = "<body><div>first <span>part</span></div><div><div>second</div></div></body>"
    text = html_to_markdown(html)
    assert text.index("first part") < text.index("second")


def test_bytes_and_odd_markup_do_not_break_it():
    assert "caf" in html_to_markdown("<body><p>café <b>open</p></body>".encode("utf-8"))
    assert html_to_markdown(b"") == "\n"
