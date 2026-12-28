# Expected monthly cost, uksouth, USD

Source: Azure Retail Prices API (https://prices.azure.com/api/retail/prices). Read on 2026-12-28.
Assumptions: 40 active hours and 100,000 requests per month, 1 vCPU and 2 GiB.

| Item | Meter price | Unit | Month |
|---|---|---|---|
| Container Apps vCPU | 3.4e-05 | 1 Second | 0.00 |
| Container Apps memory | 4e-06 | 1 GiB Second | 0.00 |
| Container Apps requests | 0.4 | 1M | 0.00 |
| PostgreSQL B1ms compute | 0.019 | 1 Hour | 13.87 |
| PostgreSQL storage, 32 GiB | 0.133 | 1 GB/Month | 4.26 |
| Private DNS zone | 0.5 | 1 | 0.50 |
| Load balancer (made by the VNet environment) | 0.025 | 1 Hour | 18.25 |
| Public IPv4 addresses x 2 | 0.005 | 1 Hour | 7.30 |
| **Total** | | | **44.18** |

If one replica never scales to zero, Container Apps compute is about 102.82 more (active rate).
Not included: Log Analytics above its free grant (the workspace has a 0.15 GB daily cap), data egress,
backup above the included size, the container registry, load balancer data processing, and the LLM that a
caller uses. The load balancer and the public addresses bill for all hours, also when the app is at zero.
