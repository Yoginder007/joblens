"""Where a job is, read from the many ways companies write it.

"Bangalore, Karnataka", "Bengaluru; Gurugram" and "Hybrid in Bangalore, India" all
name Bengaluru. JobLens is about work in India, so only Indian cities are told
apart. Of any other place it is enough to know that it isn't in India.
"""
import re

INDIA = "India"
REMOTE = "Remote"

# City → older names, misspellings, and parts of it that companies write instead.
_CITIES: dict[str, tuple[str, ...]] = {
    "Ahmedabad": ("amdavad",),
    "Belagavi": ("belgaum",),
    "Bengaluru": ("bangalore", "banglore", "bengalore", "blr"),
    "Bhubaneswar": ("bhubaneshwar",),
    "Chennai": ("madras",),
    "Delhi": ("new delhi", "delhi ncr", "ncr"),
    "Gandhinagar": ("gift city",),
    "Gurugram": ("gurgaon",),
    "Hubballi": ("hubli",),
    "Hyderabad": ("secunderabad", "gachibowli", "hitec city"),
    "Kochi": ("cochin", "ernakulam"),
    "Kolkata": ("calcutta",),
    "Kozhikode": ("calicut",),
    "Mangaluru": ("mangalore",),
    "Mohali": ("sas nagar",),
    "Mumbai": ("bombay", "navi mumbai", "thane"),
    "Mysuru": ("mysore",),
    "Nashik": ("nasik",),
    "Noida": ("greater noida",),
    "Panaji": ("panjim",),
    "Prayagraj": ("allahabad",),
    "Puducherry": ("pondicherry",),
    "Pune": ("pimpri", "chinchwad", "hinjewadi", "hinjawadi"),
    "Thiruvananthapuram": ("trivandrum",),
    "Tiruchirappalli": ("trichy",),
    "Vadodara": ("baroda",),
    "Vijayawada": ("vijaywada",),
    "Visakhapatnam": ("vishakhapatnam", "vizag"),
    **dict.fromkeys(
        (
            "Agra", "Aligarh", "Amritsar", "Aurangabad", "Bhopal", "Chandigarh", "Coimbatore", "Dehradun",
            "Durgapur", "Faridabad", "Ghaziabad", "Guntur", "Guwahati", "Gwalior", "Hosur", "Indore",
            "Jabalpur", "Jaipur", "Jalandhar", "Jammu", "Jamshedpur", "Jodhpur", "Kannur", "Kanpur",
            "Kolhapur", "Kollam", "Lucknow", "Ludhiana", "Madurai", "Meerut", "Nagpur", "Panchkula", "Patiala",
            "Patna", "Raipur", "Rajkot", "Ranchi", "Siliguri", "Sonipat", "Srinagar", "Surat", "Thrissur",
            "Tirupati", "Udaipur", "Varanasi", "Vellore", "Warangal",
        ),
        (),
    ),
}

_INDIA_OR_STATE = (
    "india", "ind", "bharat",
    "andhra pradesh", "arunachal pradesh", "assam", "bihar", "chhattisgarh", "goa", "gujarat", "haryana",
    "himachal pradesh", "jharkhand", "karnataka", "kashmir", "kerala", "ladakh", "madhya pradesh",
    "maharashtra", "manipur", "meghalaya", "mizoram", "nagaland", "odisha", "orissa", "punjab", "rajasthan",
    "sikkim", "tamil nadu", "tamilnadu", "telangana", "tripura", "uttar pradesh", "uttarakhand", "west bengal",
)


def _any_of(names) -> re.Pattern[str]:
    """Finds the names as whole words, "Greater Noida" before "Noida"."""
    longest_first = sorted(names, key=len, reverse=True)
    return re.compile(rf"(?<![a-z])(?:{'|'.join(map(re.escape, longest_first))})(?![a-z])")


_CITY_OF = {name: city for city, others in _CITIES.items() for name in (city.lower(), *others)}
_CITY = _any_of(_CITY_OF)
_COUNTRY = _any_of(_INDIA_OR_STATE)


def other_names(city: str) -> tuple[str, ...]:
    """What people may call this city, too: "bangalore", "blr"."""
    return _CITIES.get(city, ())


def indian_cities(text: str | None) -> list[str]:
    """Every Indian city in the text, each once and in today's spelling."""
    return list(dict.fromkeys(_CITY_OF[name] for name in _CITY.findall((text or "").lower())))


def is_in_india(text: str | None) -> bool:
    """Only when India, a state or a city is named. A bare "Remote" is no place in India:
    at a global company it usually means the home country."""
    text = (text or "").lower()
    return bool(_CITY.search(text) or _COUNTRY.search(text))


def places_of(location: str | None, work_model: str | None) -> list[str]:
    """Everything a job can be found under: its Indian cities, "India" and "Remote"."""
    places = indian_cities(location)
    if is_in_india(location):
        places.append(INDIA)
    if work_model == "remote":
        places.append(REMOTE)
    return places


def places_meant_by(text: str) -> list[str]:
    """What someone looks for: "bangalore" is Bengaluru. Empty when it is no place we know."""
    whole_text = {INDIA.lower(): INDIA, REMOTE.lower(): REMOTE}.get(text.strip().lower())
    return [whole_text] if whole_text else indian_cities(text)
