from app.parsers.field_parser import parse_cv_text


def test_parser_extracts_basic_fields():
    text = """
    Jane Doe
    jane.doe@example.com
    +1 555 123 9999

    Skills
    Python, FastAPI, SQL

    Experience
    Senior Python Developer at Acme 2020 - 2024

    Education
    BSc Computer Science - State University 2019

    Languages
    English, French
    """

    parsed = parse_cv_text(text)

    assert parsed.contact.email == "jane.doe@example.com"
    assert "Python" in parsed.skills
    assert parsed.experience
    assert parsed.education


def test_parser_splits_experience_company_title_dates():
    text = """
    John Smith
    john.smith@example.com

    Experience
    Senior Backend Engineer at Acme Corp | Jan 2020 - Present
    Software Engineer - Beta Systems - 2017 - 2019

    Education
    Bachelor of Science in Computer Science - City University - 2016
    """

    parsed = parse_cv_text(text)

    assert len(parsed.experience) >= 2
    first = parsed.experience[0]
    assert first.title and "Backend" in first.title
    assert first.company and "Acme" in first.company
    assert first.start_date and "2020" in first.start_date
    assert first.end_date == "Present"

    edu = parsed.education[0]
    assert edu.degree is not None
    assert edu.institution is not None
    assert edu.year == "2016"
