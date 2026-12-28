-- One row for each evidence sentence of a question.
select
    qid,
    question_type,
    evidence.url as url,
    trim(evidence.fact) as fact
from (select qid, question_type, unnest(evidence_list) as evidence from {{ ref('stg_questions') }})
