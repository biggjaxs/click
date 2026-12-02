"""v1.35 job applications: the person approves the list; nothing is submitted without asking; LinkedIn is never
submitted by Roxxe."""
import pytest

from app import jobs


@pytest.mark.parametrize("text", ["apply to jobs for me", "apply for barista jobs in duluth", "submit job applications",
                                  "apply to some internships"])
def test_apply_requests(text):
    assert jobs.APPLY_RE.search(text)


@pytest.mark.parametrize("text", ["what is a job", "i have a job interview tomorrow", "play my job playlist"])
def test_not_apply_requests(text):
    assert not jobs.APPLY_RE.search(text)


def test_only_real_job_posts_for_the_role():
    ok = jobs.parse_result({"title": "Job Application for Barista at SpaceX", "url": "https://boards.greenhouse.io/spacex/jobs/1"})
    assert ok["company"] == "Spacex" and jobs.matches_role(ok, "barista")
    assert jobs.parse_result({"title": "Terrabis jobs", "url": "https://jobs.lever.co/terrabis"}) is None
    assert jobs.parse_result({"title": "1,234 barista jobs in Minneapolis", "url": "https://www.indeed.com/q-barista/jobs"}) is None
    li = jobs.parse_result({"title": "Eurest USA hiring BARISTA (FULL TIME) in Minneapolis | LinkedIn",
                            "url": "https://www.linkedin.com/jobs/view/4443396984/"})
    assert li["linkedin"] and li["company"] == "Eurest USA"
    assert not jobs.matches_role({"title": "Senior Data Scientist"}, "barista")


def test_the_person_picks():
    assert jobs.picked("apply to all", 5) == [0, 1, 2, 3, 4]
    assert jobs.picked("1, 3 and 4", 5) == [0, 2, 3]
    assert jobs.picked("hmm", 5) is None
    assert "nothing is sent until you choose" in jobs.show_list([{"title": "Barista", "company": "Starbucks",
                                                                   "url": "https://x.example/j", "linkedin": False}])


def test_resume_basics():
    b = jobs.basics("JAXON HOVLAND\nDuluth, MN\njax@example.com | (218) 555-0100\nlinkedin.com/in/jaxon-h\n\nSkills ...")
    assert b == {"email": "jax@example.com", "phone": "(218) 555-0100", "linkedin": "https://www.linkedin.com/in/jaxon-h",
                 "name": "Jaxon Hovland"}


def test_coupons_and_deals():
    from app import deals

    assert deals.store_of("https://www.target.com/checkout") == "target"
    assert deals.COUPON_RE.search("can you find me a coupon") and deals.COUPON_RE.search("any promo codes?")
    assert deals.CHEAPER_RE.search("is there a cheaper version of this")
    assert not deals.COUPON_RE.search("what is a coupon book")
    res = [{"title": "Target Promo Code: SAVENOW25 - 25% off", "snippet": "Use code SAVENOW25. Verified CODES updated"},
           {"title": "Target coupon CODES December", "snippet": "promotions and DECEMBER deals, code WELCOME10"}]
    codes = deals.codes_from(res, "target")
    assert codes[0] == "SAVENOW25" and "WELCOME10" in codes
    assert not {"CODES", "DECEMBER", "TIONS"} & set(codes)
    assert len(deals.codes_from(res * 10, "target")) <= deals.MAX_TRIES
