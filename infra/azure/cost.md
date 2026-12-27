# Expected monthly cost, uksouth, USD

Source: Azure Retail Prices API (https://prices.azure.com/api/retail/prices). Read on 2026-12-27.
Assumptions: 40 active hours and 100,000 requests per month, 1 vCPU and 2 GiB.

| Item | Meter price | Unit | Month |
|---|---|---|---|
| Container Apps vCPU | 3.4e-05 | 1 Second | 0.00 |
| Container Apps memory | 4e-06 | 1 GiB Second | 0.00 |
| Container Apps requests | 0.4 | 1M | 0.00 |
| PostgreSQL B1ms compute | 0.019 | 1 Hour | 13.87 |
| PostgreSQL storage, 32 GiB | 0.133 | 1 GB/Month | 4.26 |
| Private DNS zone | 0.5 | 1 | 0.50 |
| **Total** | | | **18.63** |

If one replica never scales to zero, Container Apps compute is about 102.82 more (active rate).
Not included: Log Analytics above its free grant (the workspace has a 0.15 GB daily cap), data egress,
backup above the included size, the container registry, and the LLM that a caller uses.
