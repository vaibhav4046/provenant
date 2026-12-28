-- A question has no evidence if, and only if, it has no answer in the archive. Rows returned = failures.
select q.qid, q.question_type
from {{ ref('stg_questions') }} as q
left join (select distinct qid from {{ ref('stg_evidence') }}) as e on e.qid = q.qid
where (e.qid is null) != (q.question_type = 'null_query')
