-- One row for each raw article. Trims text and turns empty strings into NULL, so a test can count them.
select
    url,
    trim(title) as title,
    nullif(trim(author), '') as author,
    trim(source) as publisher,
    lower(trim(category)) as category,
    cast(published_at as timestamptz) as published_at,
    body,
    length(body) as body_chars,
    md5(body) as body_md5
from read_json_auto('{{ var("data_dir") }}/corpus.json', maximum_object_size = 100000000)
