-- How many publishers and articles each question needs.
select
    e.qid,
    e.question_type,
    count(distinct e.url) as articles,
    count(distinct a.publisher) as publishers
from {{ ref('stg_evidence') }} as e
join {{ ref('stg_articles') }} as a on a.url = e.url
group by e.qid, e.question_type
