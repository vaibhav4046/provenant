-- One row for each benchmark question. The raw file has no id, so the row number is the id (file order).
select
    printf('q%04d', row_number() over () - 1) as qid,
    query,
    trim(answer) as answer,
    question_type,
    evidence_list
from read_json_auto('{{ var("data_dir") }}/MultiHopRAG.json', maximum_object_size = 100000000)
