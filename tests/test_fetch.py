"""The slicing that gets round the NBN Atlas 5,000-record cap, tested against a fake API."""
import brqa.fetch as f


def test_slices_cover_the_total_and_respect_the_cap(monkeypatch):
    facets = {
        "year": [('year:"2015"', 7000), ('year:"2016"', 5000)],
        "month": [('month:"1"', 4000), ('month:"2"', 2500)],   # 500 of 2015 have no month
    }

    def fake_get_json(url, params):
        p = {}
        for k, v in params:
            p.setdefault(k, []).append(v)
        if "facets" in p:
            field = p["facets"][0]
            return {"facetResults": [{"fieldResult": [{"fq": q, "count": n} for q, n in facets[field]]}]}
        return {"totalRecords": 0}

    monkeypatch.setattr(f, "get_json", fake_get_json)
    monkeypatch.setattr(f, "nbn_count", lambda fqs: 500)
    slices = f.plan_slices([], 12000)
    assert sum(n for _, n in slices) == 12000
    assert all(n <= f.CAP for _, n in slices)
    assert (['year:"2015"', "-month:*"], 500) in slices
