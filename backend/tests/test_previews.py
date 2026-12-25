"""The preview of a job in the list. The texts are from real postings, shortened."""
from app.domains.ingestion.facts import read_facts

TEAM = (
    "Amazon Global Logistics moves millions of shipments across borders every year. We are looking for an engineer "
    "to build the automation that keeps them moving, from the first mile to the customer's door."
)
NEEDED = "\n\nBasic qualifications\n" + "- 3+ years of non-internship professional software development experience\n" * 4


def _preview(description: str) -> str:
    return read_facts("Software Engineer", "Amazon", description, "Bengaluru")[0]["summary"]


def test_it_says_what_the_job_is_and_not_what_one_must_bring():
    assert _preview(TEAM + NEEDED).startswith("Amazon Global Logistics moves millions of shipments")
    assert _preview("We are hiring." + NEEDED).startswith("3+ years of")  # nothing better there
    tasks = "\n\nWhat you'll do\n" + "- Build the services in Go that plan every single shipment.\n" * 5
    assert _preview(TEAM + tasks + NEEDED).startswith("Build the services in Go")


def test_ads_with_the_same_words_differ_by_their_skill():
    """Accenture posted 72 of them within 20 minutes, all with the same title."""
    ad = (
        "Project Role : Custom Software Engineer Project Role Description : Develop custom software solutions. "
        "Must have skills : {} Good to have skills : NA Minimum 5 year(s) of experience is required"
    )
    assert _preview(ad.format("SAP for Banking")).startswith("Must have skills: SAP for Banking. Develop custom software solutions.")
    assert _preview(ad.format("NA")).startswith("Develop custom software solutions.")
