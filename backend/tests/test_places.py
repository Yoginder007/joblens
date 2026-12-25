"""Where a job is, with spellings that companies really use."""
import pytest

from app.services.places import indian_cities, is_in_india, places_meant_by, places_of


@pytest.mark.parametrize("location, cities", [
    ("Bangalore, Karnataka", ["Bengaluru"]),
    ("Bengaluru; Gurugram", ["Bengaluru", "Gurugram"]),
    ("Hybrid in Bangalore, India", ["Bengaluru"]),
    ("BLR - Embassy Tech Village", ["Bengaluru"]),
    ("Noida, Uttar Pradesh / Gurgaon, Haryana", ["Noida", "Gurugram"]),
    ("Greater Noida", ["Noida"]),
    ("Navi Mumbai", ["Mumbai"]),
    ("Thiruvananthapuram, Kerala", ["Thiruvananthapuram"]),
    ("Hyderabad, Telangana, IND", ["Hyderabad"]),
    ("Bangalore, Bengaluru, Karnataka", ["Bengaluru"]),
    ("Karnataka, India", []),
    ("San Francisco, CA", []),
    ("", []),
    (None, []),
])
def test_every_spelling_of_a_city_is_the_same_city(location, cities):
    assert indian_cities(location) == cities


@pytest.mark.parametrize("location, expected", [
    ("India", True),
    ("Remote, India", True),
    ("Haryana", True),
    ("Pune, MH, IND", True),
    ("Ahmedabad", True),
    # They only contain the letters of an Indian place.
    ("Indianapolis, Indiana", False),
    ("Jakarta, Indonesia", False),
    ("Remote, US", False),
    # Could be anywhere, and at a global company it usually isn't India.
    ("Remote", False),
    ("Distributed", False),
    ("N/A", False),
    (None, False),
])
def test_in_india(location, expected):
    assert is_in_india(location) is expected


def test_a_job_can_be_found_under_its_cities_india_and_remote():
    assert places_of("Bangalore / Pune", "hybrid") == ["Bengaluru", "Pune", "India"]
    assert places_of("Remote, India", "remote") == ["India", "Remote"]
    assert places_of("London", None) == []
    assert places_of(None, "remote") == ["Remote"]


@pytest.mark.parametrize("typed, places", [
    ("bangalore", ["Bengaluru"]),
    ("Bengaluru, Karnataka", ["Bengaluru"]),
    (" INDIA ", ["India"]),
    ("remote", ["Remote"]),
    ("gurgaon", ["Gurugram"]),
    ("Koramangala", []),
    ("", []),
])
def test_what_people_type(typed, places):
    assert places_meant_by(typed) == places
