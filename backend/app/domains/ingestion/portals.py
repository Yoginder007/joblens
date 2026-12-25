"""The sources that JobLens reads.

Only sources that return real postings are listed. Companies on Workday or with their
own system have no public interface; their openings can still arrive through the
search engines at the end of the list.
"""
from dataclasses import dataclass
from typing import Literal

from app.core.config import get_settings

Tier = Literal["free", "paid", "all"]


@dataclass(frozen=True)
class Portal:
    name: str
    reader: str  # which function in scrapers.py reads it
    careers_url: str  # the page for people
    group: Literal["india", "global", "aggregator"]
    board: str = ""  # the company's name in the address of its job board

    @property
    def is_board(self) -> bool:
        """One company's own list, which is complete. The others are search engines."""
        return self.group != "aggregator"

    @property
    def costs_money(self) -> bool:
        return self.reader.startswith("apify")

    @property
    def is_set_up(self) -> bool:
        settings = get_settings()
        return {
            "adzuna": settings.adzuna_enabled,
            "apify_linkedin": settings.apify_enabled and bool(settings.APIFY_LINKEDIN_ACTOR),
            "apify_indeed": settings.apify_enabled and bool(settings.APIFY_INDEED_ACTOR),
        }.get(self.reader, True)


PORTALS: dict[str, Portal] = {
    portal.name: portal for portal in (
        # Indian companies
        Portal("Paytm", "lever", "https://jobs.lever.co/paytm", "india", "paytm"),
        Portal("Meesho", "lever", "https://careers.meesho.com/", "india", "meesho"),
        Portal("Razorpay", "greenhouse", "https://razorpay.com/jobs/", "india", "razorpaysoftwareprivatelimited"),
        Portal("CRED", "lever", "https://careers.cred.club/", "india", "cred"),
        Portal("Groww", "greenhouse", "https://groww.in/careers", "india", "groww"),
        Portal("InMobi", "greenhouse", "https://www.inmobi.com/company/careers", "india", "inmobi"),
        Portal("Hevo Data", "lever", "https://hevodata.com/careers/", "india", "hevodata"),
        Portal("HackerRank", "greenhouse", "https://www.hackerrank.com/careers", "india", "hackerrank"),
        Portal("Fi (epiFi)", "lever", "https://fi.money/careers", "india", "epifi"),
        # Global companies: only their jobs in India are kept
        Portal("Amazon", "amazon", "https://www.amazon.jobs/en/", "global"),
        Portal("MongoDB", "greenhouse", "https://www.mongodb.com/careers", "global", "mongodb"),
        Portal("Okta", "greenhouse", "https://www.okta.com/company/careers/", "global", "okta"),
        Portal("Twilio", "greenhouse", "https://www.twilio.com/en-us/company/jobs", "global", "twilio"),
        Portal("Elastic", "greenhouse", "https://www.elastic.co/careers/", "global", "elastic"),
        Portal("GitLab", "greenhouse", "https://about.gitlab.com/jobs/", "global", "gitlab"),
        Portal("Cloudflare", "greenhouse", "https://www.cloudflare.com/careers/", "global", "cloudflare"),
        Portal("Datadog", "greenhouse", "https://careers.datadoghq.com/", "global", "datadog"),
        Portal("Coinbase", "greenhouse", "https://www.coinbase.com/careers", "global", "coinbase"),
        Portal("Stripe", "greenhouse", "https://stripe.com/jobs", "global", "stripe"),
        Portal("Databricks", "greenhouse", "https://www.databricks.com/company/careers", "global", "databricks"),
        Portal("Airbnb", "greenhouse", "https://careers.airbnb.com/", "global", "airbnb"),
        # Search engines over many companies
        Portal("Adzuna", "adzuna", "https://www.adzuna.in/", "aggregator"),
        Portal("LinkedIn", "apify_linkedin", "https://www.linkedin.com/jobs/", "aggregator"),
        Portal("Indeed", "apify_indeed", "https://in.indeed.com/", "aggregator"),
    )
}


def portals_by_tier(tier: Tier) -> list[Portal]:
    """"free", "paid" (billed for every run) or "all"."""
    return [portal for portal in PORTALS.values() if tier == "all" or portal.costs_money == (tier == "paid")]
