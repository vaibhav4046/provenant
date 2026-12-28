"""Expected monthly cost of infra/azure, priced from the public Azure Retail Prices API (no login).

    python infra/azure/cost.py            # writes infra/azure/cost.md

The usage figures are ASSUMPTIONS for a low-traffic portfolio demo. Change them and run again.
Free grants and the storage price of Log Analytics come from the pricing pages, so check them there.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

API = "https://prices.azure.com/api/retail/prices"
REGION = "uksouth"
HOURS = 730
# Assumptions
ACTIVE_HOURS = 40  # hours per month with at least one replica running (scale to zero otherwise)
REQUESTS = 100_000
VCPU, GIB = 1.0, 2.0
# Monthly free grant of the Container Apps consumption plan (azure.microsoft.com/pricing/details/container-apps)
FREE_VCPU_S, FREE_GIB_S, FREE_REQUESTS = 180_000, 360_000, 2_000_000
# main.tf makes an external environment in our VNet: one address for egress and one for ingress.
PUBLIC_IPS = 2


def get(url: str) -> dict:  # type: ignore[type-arg]
    """One page. The API answers 429 when it is busy, so wait and try again."""
    for wait in (15, 30, 60, 120, None):
        try:
            with urllib.request.urlopen(url, timeout=60) as r:  # noqa: S310 - fixed https host
                return json.load(r)
        except urllib.error.HTTPError as exc:
            if exc.code != 429 or wait is None:
                raise
            time.sleep(wait)
    raise AssertionError("unreachable")


def prices(filter_: str) -> list[dict]:  # type: ignore[type-arg]
    query = urllib.parse.urlencode({"currencyCode": "USD", "$filter": filter_})
    url: str | None = f"{API}?{query}"
    out: list[dict] = []  # type: ignore[type-arg]
    while url:
        page = get(url)
        out += [i for i in page["Items"] if i["type"] == "Consumption"]
        url = page.get("NextPageLink")
    return out


def pick(rows: list[dict], **want: str) -> dict:  # type: ignore[type-arg]
    """The one meter that matches. Zero or two matches mean that the filter is wrong: stop."""
    got = [r for r in rows if all(r[k] == v for k, v in want.items()) and r["unitPrice"] > 0]
    found = {(r["meterName"], r["unitPrice"], r["unitOfMeasure"]) for r in got}
    if len(found) != 1:
        raise SystemExit(f"expected one price for {want}, found {sorted(found)}")
    return got[0]


def main() -> None:
    apps = prices(f"serviceName eq 'Azure Container Apps' and armRegionName eq '{REGION}'")
    pg = prices(f"serviceName eq 'Azure Database for PostgreSQL' and armRegionName eq '{REGION}'")
    dns = prices("serviceName eq 'Azure DNS' and skuName eq 'Private'")
    # A Container Apps environment in your own VNet bills a Standard load balancer and static public IPs
    # (learn.microsoft.com/azure/container-apps/custom-virtual-networks, "Managed resources").
    lbs = prices("serviceName eq 'Load Balancer' and armRegionName eq 'Global' and skuName eq 'Standard'")
    ips = prices(
        "serviceName eq 'Virtual Network' and productName eq 'IP Addresses' and skuName eq 'Standard' "
        f"and armRegionName eq '{REGION}'"
    )

    vcpu = pick(apps, meterName="Standard vCPU Active Usage")
    mem = pick(apps, meterName="Standard Memory Active Usage")
    req = pick(apps, meterName="Standard Requests")
    compute = pick(
        [r for r in pg if r["productName"].endswith("Flexible Server Burstable BS Series Compute")], meterName="B1MS"
    )
    storage = pick(
        [r for r in pg if r["productName"] == "Azure Database for PostgreSQL Flex Server Storage"],
        meterName="Storage Data Stored",
    )
    zone = [r for r in dns if r["meterName"] == "Private Zone" and r["tierMinimumUnits"] == 0]
    zone_price = min(r["unitPrice"] for r in zone)

    lb = pick(lbs, meterName="Standard Included LB Rules and Outbound Rules")
    ip = pick(ips, meterName="Standard IPv4 Static Public IP")

    seconds = ACTIVE_HOURS * 3600
    lines = [
        ("Container Apps vCPU", vcpu["unitPrice"] * max(seconds * VCPU - FREE_VCPU_S, 0), vcpu),
        ("Container Apps memory", mem["unitPrice"] * max(seconds * GIB - FREE_GIB_S, 0), mem),
        ("Container Apps requests", req["unitPrice"] * max(REQUESTS - FREE_REQUESTS, 0) / 1_000_000, req),
        ("PostgreSQL B1ms compute", compute["unitPrice"] * HOURS, compute),
        ("PostgreSQL storage, 32 GiB", storage["unitPrice"] * 32, storage),
        ("Private DNS zone", zone_price, zone[0]),
        ("Load balancer (made by the VNet environment)", lb["unitPrice"] * HOURS, lb),
        (f"Public IPv4 addresses x {PUBLIC_IPS}", ip["unitPrice"] * HOURS * PUBLIC_IPS, ip),
    ]
    total = sum(cost for _, cost, _ in lines)
    always_on = vcpu["unitPrice"] * max(HOURS * 3600 * VCPU - FREE_VCPU_S, 0) + mem["unitPrice"] * max(
        HOURS * 3600 * GIB - FREE_GIB_S, 0
    )
    text = [
        f"# Expected monthly cost, {REGION}, USD",
        "",
        f"Source: Azure Retail Prices API ({API}). Read on {datetime.now(UTC):%Y-%m-%d}.",
        f"Assumptions: {ACTIVE_HOURS} active hours and {REQUESTS:,} requests per month, {VCPU:g} vCPU and {GIB:g} GiB.",
        "",
        "| Item | Meter price | Unit | Month |",
        "|---|---|---|---|",
        *[f"| {n} | {r['unitPrice']:g} | {r['unitOfMeasure']} | {cost:.2f} |" for n, cost, r in lines],
        f"| **Total** | | | **{total:.2f}** |",
        "",
        f"If one replica never scales to zero, Container Apps compute is about {always_on:.2f} more (active rate).",
        "Not included: Log Analytics above its free grant (the workspace has a 0.15 GB daily cap), data egress,",
        "backup above the included size, the container registry, load balancer data processing, and the LLM that a",
        "caller uses. The load balancer and the public addresses bill for all hours, also when the app is at zero.",
    ]
    out = Path(__file__).with_name("cost.md")
    out.write_text("\n".join(text) + "\n", encoding="utf-8")
    print("\n".join(text))


if __name__ == "__main__":
    main()
