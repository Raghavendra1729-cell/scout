import pytest

from app.services import extract

from files import lines, pdf, word

SENTENCE = "Sold accounting software to small businesses for three years."


def test_reads_a_pdf():
    found = extract.read(pdf(lines("Account Executive", SENTENCE)), "cv.pdf")

    assert found.text.splitlines() == ["Account Executive", SENTENCE]
    assert found.warning is None


def test_reads_word_including_tables_and_the_header():
    data = word(paragraphs=["Profile line that is long enough to count as text."],
                table=[["CRM", "Salesforce"]], header="Meera Nair")

    text = extract.read(data, "cv.docx").text

    for part in ("Meera Nair", "Profile line", "CRM", "Salesforce"):
        assert part in text


def test_reads_plain_text():
    assert extract.read(SENTENCE.encode(), "cv.txt").text == SENTENCE


def test_two_columns_are_read_one_after_the_other():
    left = ["Skills", "Cold calling", "Negotiation", "HubSpot", "Excel", "Languages", "Hindi", "English"]
    right = ["Sold cloud accounting software", "subscriptions to small", "businesses across the western",
             "region. Achieved most of the", "annual quota and updated the", "system after every customer",
             "call. Coached four new people", "through their first quarter."]
    items = []
    for row, (a, b) in enumerate(zip(left, right)):  # written row by row, mixing the columns
        items += [(50, 800 - row * 15, a), (300, 800 - row * 15, b)]

    text = extract.read(pdf(items), "cv.pdf").text

    assert "Sold cloud accounting software\nsubscriptions to small\nbusinesses" in text
    assert "Cold calling\nNegotiation" in text


def test_dates_on_the_right_stay_next_to_their_job():
    items = []
    for row in range(12):
        items += [(50, 800 - row * 15, f"Sales associate, company number {row}"),
                  (480, 800 - row * 15, f"20{10 + row}")]

    text = extract.read(pdf(items), "cv.pdf").text

    assert "Sales associate, company number 0 2010" in text


@pytest.mark.parametrize("data, name", [
    (b"%PDF-1.4 this is not really a pdf", "broken.pdf"),
    (pdf([]), "scan.pdf"),
    (pdf(lines("Hi")), "nearly-empty.pdf"),
    (pdf(lines(SENTENCE), password="secret"), "locked.pdf"),
    (b"not a zip file", "broken.docx"),
    (b"\x00\x01\x02" * 100, "binary.txt"),
])
def test_a_file_that_cannot_be_read_says_so(data, name):
    with pytest.raises(extract.Unreadable):
        extract.read(data, name)


def test_a_pdf_with_one_unreadable_page_warns():
    found = extract.read(pdf(lines(SENTENCE), []), "cv.pdf")

    assert "page 2" in found.warning


@pytest.mark.parametrize("data, name, why", [
    (b"x" * (extract.MAX_BYTES + 1), "big.pdf", "5 MB"),
    (pdf(*[lines(SENTENCE)] * 11), "long.pdf", "10 pages"),
    (b"x " * 30_000, "long.txt", "too long"),
    (b"hello", "cv.exe", "PDF, Word"),
    (b"", "empty.pdf", "empty"),
])
def test_files_outside_the_limits_are_refused(data, name, why):
    with pytest.raises(extract.Refused, match=why):
        extract.read(data, name)


def test_a_long_line_in_the_left_column_does_not_leave_the_top_rows_mixed():
    left = ["Rahul Verma", "a.very.long.address@example.com", "Skills", "Cold calling", "Negotiation",
            "HubSpot", "Excel", "Languages", "Hindi", "English"]
    right = ["Sold cloud accounting software", "subscriptions to small", "businesses across the western",
             "region. Achieved most of the", "annual quota and updated the", "system after every customer",
             "call. Coached four new people", "through their first quarter.", "Sold broadband plans to",
             "offices and shops."]
    items = []
    for row, (a, b) in enumerate(zip(left, right)):
        items += [(50, 800 - row * 15, a), (300, 800 - row * 15, b)]

    text = extract.read(pdf(items), "cv.pdf").text

    assert "Sold cloud accounting software\nsubscriptions to small\nbusinesses" in text
    assert "a.very.long.address@example.com" in text


def test_reading_stops_as_soon_as_the_cv_is_too_long(monkeypatch):
    read = []

    def huge(page):
        read.append(page)
        return "word " * 20_000

    monkeypatch.setattr(extract, "_page", huge)

    with pytest.raises(extract.Refused, match="too long"):
        extract._pdf(pdf(*[lines(SENTENCE)] * 5))  # what runs inside the reading process
    assert len(read) == 1


def test_a_pdf_is_read_in_its_own_process_with_a_time_limit(monkeypatch):
    monkeypatch.setattr(extract, "SECONDS", 0.01)

    with pytest.raises(extract.Unreadable, match="too long or too much memory"):
        extract.read(pdf(lines("Meera Nair", "She closed 118% of the annual sales target in 2025.")), "cv.pdf")


def test_if_the_reading_process_dies_the_app_carries_on(monkeypatch):
    monkeypatch.setattr(extract, "READER", "import os; os.kill(os.getpid(), 9)")

    with pytest.raises(extract.Unreadable, match="could not be opened"):
        extract.read(pdf(lines("Meera Nair")), "cv.pdf")


def test_unknown_bullets_do_not_make_a_pdf_unreadable(monkeypatch):
    line = "(cid:127) Checked the stock and expiry dates every week"
    monkeypatch.setattr(extract, "_apart", lambda data, ending: ("\n".join([line] * 12), None))

    text = extract.read(b"%PDF", "cv.pdf")

    assert text.text.splitlines()[0] == "- Checked the stock and expiry dates every week"


def test_a_text_of_unknown_letters_is_still_unreadable(monkeypatch):
    monkeypatch.setattr(extract, "_apart", lambda data, ending: ("\n".join(["(cid:12)(cid:9)(cid:33) (cid:4)"] * 12), None))

    with pytest.raises(extract.Unreadable):
        extract.read(b"%PDF", "cv.pdf")
