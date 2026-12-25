"""What we read from the text of a posting. The sentences are from real ones."""
from datetime import datetime, timedelta, timezone

import pytest

from app.services.job_text import about_the_work, clip, job_type, posted_date, required_years, strip_html, work_model


def test_html_becomes_readable_text():
    assert strip_html("<p>Hello<br>World</p>") == "Hello\nWorld"
    assert strip_html("Plain &amp; clean") == "Plain & clean"
    escaped = "&lt;p&gt;About&amp;nbsp;you&lt;/p&gt;&lt;ul&gt;&lt;li&gt;Python&lt;/li&gt;&lt;li&gt;Go&lt;/li&gt;&lt;/ul&gt;"
    assert strip_html(escaped) == "About you\n\n• Python\n• Go"
    assert strip_html(None) == ""


def test_long_texts_are_cut_between_words():
    assert clip("short", 10) == "short"
    cut = clip("word " * 50, 32)
    assert len(cut) <= 32 and cut.endswith("word…")


@pytest.mark.parametrize("text, years", [
    ("5+ years of experience in Java", 5),
    ("3-6 years of backend development experience", 3),  # the lower end is what they ask for
    ("You have 8 to 10 years of industry experience", 8),
    ("Five (5)+ years of experience with distributed systems", 5),
    ("Minimum 2.5 yrs of experience", 2),
    ("8+ years of experience building services\n• 2 years with React", 8),
    ("4+ years of professional experience required.\nNice to have: 7+ years with Kubernetes", 4),
    ("6 months to 1 year of experience", 0),
    ("18+ years of experience in software engineering", 18),
    # Years of education aren't years of experience
    ("Minimum 5 year(s) of experience is required Educational Qualification : 15 years full time education", 5),
    ("3+ years of experience and 16 years of regular full-time education", 3),
    ("A 15 years full time education is required", None),
    ("6 years of experience in education technology", 6),
    # Not about the person
    ("We have grown for 10 years and are 500 people.", None),
    ("In the last 5 years we doubled our team.", None),
    ("Our founders have 40 years of combined experience.", None),
    ("You must be at least 18 years old.", None),
    ("You modernize a 15+ year-old platform.\n- 3+ years of professional software development experience", 3),
    ("Bachelor's degree or a 4 year degree program", None),
    ("We ship every day.", None),
    ("", None),
])
def test_required_years(text, years):
    assert required_years("Backend Engineer", text) == years


def test_a_job_for_beginners_needs_no_years():
    assert required_years("Software Engineer Intern", "Learn with us.") == 0
    assert required_years("Software Engineer", "Learn with us.") is None


@pytest.mark.parametrize("stated, text, expected", [
    (["Hybrid"], "", "hybrid"),
    (["remote"], "", "remote"),
    (["In-Office"], "", "on-site"),
    ([None, "Remote, India"], "", "remote"),
    ([None, "Bengaluru"], "Work mode: Hybrid", "hybrid"),
    ([None, "Bengaluru"], "This is a remote position.", "remote"),
    # Named somewhere in the text, but not about this job
    ([None, "Bengaluru"], "You will debug remote servers with a hybrid cloud.", None),
    # The tag for LinkedIn, as companies really write it
    ([None, "Bengaluru"], "B.E. Computer Science or equivalent\n#LI-Hybrid", "hybrid"),
    ([None, "Bengaluru"], "Equivalent experience. #LI_Hybrid.", "hybrid"),
    ([None, "Bengaluru"], "# LI_Hybrid", "hybrid"),
    ([None, "Bengaluru"], "#LI - Hybrid", "hybrid"),
    ([None, "Bengaluru"], "#Linkedin_Hybrid", "hybrid"),
    ([None, "Bengaluru"], "#LI-Onsite #LI-DS1", "on-site"),
    ([None, "Bengaluru"], "#LI-REMOTE", "remote"),
    ([None, "Bengaluru"], "#LI-DS1 #LI_P19151_3559177", None),
    (["ON_SITE", "Bengaluru"], "#LI-Remote", "on-site"),  # the source's own field comes first
    ([None, None], "", None),
])
def test_work_model(stated, text, expected):
    assert work_model(*stated, text=text) == expected


@pytest.mark.parametrize("stated, title, expected", [
    ("Full-time", "", "full-time"),
    ("FULL_TIME", "", "full-time"),
    ("permanent full_time", "", "full-time"),
    ("Contractor", "", "contract"),
    ("Part time", "", "part-time"),
    (None, "Software Engineer Intern", "internship"),
    (None, "Engineer, Internal Tools", None),
    ("Regular", "", None),
    (None, "", None),
])
def test_job_type(stated, title, expected):
    assert job_type(stated, title) == expected


@pytest.mark.parametrize("raw, expected", [
    ("2026-09-16T09:11:57-04:00", "2026-09-16T13:11:57+00:00"),  # Greenhouse
    (1757916149833, "2025-09-15T06:02:29.833000+00:00"),         # Lever
    ("December 24, 2025", "2025-12-24T00:00:00+00:00"),          # Amazon
    ("2026-10-01T08:00:00Z", "2026-10-01T08:00:00+00:00"),       # Apify
    ("30+ days ago", None),
    ("2999-01-01", None),
    ("0001-01-01T00:00:00+05:30", None),
    ("", None),
    (None, None),
])
def test_posted_date(raw, expected):
    parsed = posted_date(raw)
    assert (parsed.isoformat() if parsed else None) == expected


def test_a_date_in_another_time_zone():
    india = timezone(timedelta(hours=5, minutes=30))
    assert posted_date("2026-10-01T08:00:00", india).isoformat() == "2026-10-01T02:30:00+00:00"
    now = datetime.now(timezone.utc)
    assert now <= posted_date((now + timedelta(hours=5)).isoformat()) < now + timedelta(minutes=1)  # not in the future


def test_only_the_part_about_the_work_is_compared():
    about_us = "Acme is a payments company loved by Python fans.\n\n"
    work = "What you'll do\n" + "• Build services in Go that move money.\n" * 20
    legal = "\nBenefits\nHealth insurance and Java classes."
    kept = about_the_work(about_us + work + legal)
    assert "in Go" in kept
    assert "Python" not in kept and "Java" not in kept
    assert about_the_work("Just one sentence.") == "Just one sentence."
