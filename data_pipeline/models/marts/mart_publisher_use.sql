-- For each publisher: share of the archive, and share of the evidence that questions need.
with archive as (
    select publisher, count(*) as articles from {{ ref('stg_articles') }} group by publisher
),
used as (
    select a.publisher, count(*) as evidence_rows, count(distinct e.url) as articles_used
    from {{ ref('stg_evidence') }} as e
    join {{ ref('stg_articles') }} as a on a.url = e.url
    group by a.publisher
)
select
    archive.publisher,
    archive.articles,
    coalesce(used.articles_used, 0) as articles_used,
    coalesce(used.evidence_rows, 0) as evidence_rows,
    archive.articles / sum(archive.articles) over () as share_of_archive,
    coalesce(used.evidence_rows, 0) / sum(coalesce(used.evidence_rows, 0)) over () as share_of_evidence
from archive
left join used on used.publisher = archive.publisher
