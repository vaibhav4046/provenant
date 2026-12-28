# LEARN: the sanctions check

Read this first. It is the product that a person can use.

## A. The problem (`src/provenant/sanctions/`)

**Engineer.** This is entity resolution under risk. Official lists give names, aliases, birth years and document numbers. The query is what a customer wrote. A miss can break the law. A false alarm costs a person's time. So the two errors are measured together.

**5-year-old.** A guard has a list of people who must not come in. People spell their names in different ways. The guard must still spot them, and must not stop everyone called Sam.

## B. Matching

**Engineer.** Retrieval finds candidates with BM25 over words and over letter triples. Scoring compares words one to one with Jaro-Winkler and weights rare words more. A core form drops filler words such as "Ltd" or "Haji" and joins particles such as "al".

**5-year-old.** First grab the cards that look close. Then compare them letter by letter. "The" and "Ltd" do not help you find anyone.

## C. A fair test

**Engineer.** Ground truth comes from the data: entries on both lists that share a document number. Each method gets the same false-alarm budget on a development half. Results come from the other half. Without the equal budget, a method that shouts "match" more often looks better.

**5-year-old.** Everyone gets the same number of wrong guesses. Then count who finds more.

## D. The audit record and the timestamp

**Engineer.** Each check and decision is a line with the hash of the line before. A change in the middle breaks the chain. A deletion at the end does not. So the newest hash goes to a public timestamp service that uses Bitcoin. Only the hash leaves the machine.

**5-year-old.** Each page of the diary has a secret number made from the page before. You also post a photo of the last page where everyone can see the date.

## E. What a review found, and the lesson

**Engineer.** The first version passed its tests and its evaluation, and still answered NO MATCH for listed people typed without a middle name. The evaluation only asked full official names, so it could not see this. Fixes: partial person names, titles, legal forms, number formats, and a fourth answer, NOT CHECKED.

**5-year-old.** You tested your net only with big fish. A friend dropped in small fish, and they swam through.

## Ten interview questions on this product

1. **Who uses it?** A small firm or charity that checks customers and suppliers against sanctions lists.
2. **Why not a language model?** The job is matching names. A model would be slower, could invent, and would send customer names out.
3. **Why not vector search?** I measured it. It found nothing more, so it does not ship.
4. **What does it miss?** Mostly ships with a new name. They need the ship number.
5. **Did you tune on the test set?** A script picks thresholds on the development half. Later rules answered review failures. So the test half is used.
6. **What is a false alarm, and how is it measured?** A flag on a company that is not listed. I sample 5,000 from 5.2 million real ones.
7. **Why is 77% not 100%?** Some pairs have no name in common. Also, a link by number can be wrong.
8. **What would you do next?** Test on people's names, add transliteration, and add a second reviewer for strong matches.
9. **Why Bitcoin timestamps, not a private blockchain?** The only need is a public date for one hash. A private chain would prove nothing to an outsider.
10. **What is the security of the web page?** It listens on this machine only. It checks the Host header and takes only JSON. It never treats list text as HTML.

# LEARN: Phase 5

Each part has two explanations: one for an AI engineer and one for a 5-year-old. Five interview questions follow.

## 1. LangGraph agent (`src/provenant/agent.py`)

**Engineer.** A `StateGraph` with four async nodes: `plan`, `retrieve`, `generate`, `refine`. `plan` asks the model for up to 3 sub-queries. `retrieve` merges the hits of all queries round-robin and keeps the same 3,200-token budget as the other systems. A conditional edge sends the state to `refine` once when the answer abstains or a citation does not resolve. The nodes are plain functions, so `run_plain` runs the same loop without LangGraph. That isolates the cost and the value of the framework.

**5-year-old.** A helper looks for clues in a library. If the clues are not enough, the helper asks one better question and looks again. It looks twice at most, then it tells you.

## 2. pgvector (`src/provenant/pgindex.py`)

**Engineer.** Chunks and their embeddings live in PostgreSQL. `<#>` is the negative inner product, so it ranks normalised vectors by cosine similarity. Exact search is the default and matches FAISS `IndexFlatIP`; a test compares the two. The HNSW index is measured against exact search before anyone uses it.

**5-year-old.** Each page of each story gets a secret number code. Stories about the same thing get codes that are close. The computer finds the closest codes to your question.

## 3. Versioned prompts (`src/provenant/prompts/`)

**Engineer.** One file per version. `lock.json` pins the SHA-256 of each version, and a test fails when a published text changes. Run fingerprints include the prompt hashes, so cached answers from an old prompt are never reused.

**5-year-old.** You write the rules of a game on a card. You never scribble on an old card. You make a new card.

## 4. Evaluation gate (`scripts/eval_gate.py`)

**Engineer.** CI has no model. The gate replays recorded completions and embeddings, but runs retrieval, prompt building, the agent graph, parsing, citation checks and scoring for real. A change to a prompt or to the retrieved context has no recording, so the gate fails and asks for a new recording. CI also runs a negative control: a broken retriever that must fail.

**5-year-old.** Before a new toy car leaves the factory, it drives the same test track. If it is slower or falls off, it stays in the factory.

## 5. Tracing (`src/provenant/tracing.py`)

**Engineer.** OpenTelemetry API calls are no-ops until an exporter is set up. `PROVENANT_TRACE_FILE` writes one JSON span per line: each answer, each agent node and each model call with its token counts.

**5-year-old.** A robot leaves footprints. When something goes wrong, you follow the footprints.

## 6. Reranker (`src/provenant/rerank/`)

**Engineer.** BM25 gives 20 candidates. A MiniLM cross-encoder reads the question and one passage together and gives a score. We fine-tune it with a binary loss on passages that hold a gold evidence sentence. MLflow records parameters, losses and metrics. The held-out questions are never in training, but the news articles are shared, so the report also shows the questions whose evidence was never seen.

**5-year-old.** A quick helper brings 20 books. A slow, careful helper reads them and puts the best book on top.

## 7. Drift (`src/provenant/rerank/drift.py`)

**Engineer.** The Population Stability Index compares the last 500 requests with the training reference: the query length and the top score. A value above 0.25 is a large shift. It finds a change in the input, not a loss of accuracy.

**5-year-old.** If children start to ask very different questions from before, a small bell rings.

## 8. Azure Container Apps (`infra/azure/`)

**Engineer.** Terraform for a Container App that scales to zero, a manual load job, and PostgreSQL Flexible Server with `pgvector` on a private subnet. The ingress is internal by default, because the API has no authentication. The code is validated, not applied.

**5-year-old.** We drew the plan of the house and checked the drawing. We did not build the house.

## 9. Notes brief (`src/provenant/notes.py`, `scripts/brief.py`)

**Engineer.** A long task is many small tasks. Each answer is saved as soon as it is done, with a key made from the notes, the model, the prompts and the settings. A stopped run continues. A changed note makes the old answers stale. A failed question is not saved, so it runs again. The report says for each answer: cited, not found, or check.

**5-year-old.** You do a big puzzle and take a photo after each piece. If the cat jumps on the table, you do not start again.

## 10. Consistency (`scripts/consistency.py`)

**Engineer.** Accuracy asks "is it right?". Consistency asks "does it say the same thing again?". We fix the retrieved records, turn off the model cache, and ask twice more: once with the same order, once reversed. A small model can change its answer when only the order changes.

**5-year-old.** Ask a friend the same question, but show the picture cards in another order. A good friend says the same thing.

## 11. Why long tasks fail

**Engineer.** Let each step be right with probability p, and let the steps be independent. Then k steps are all right with probability p to the power k. At p = 0.9, ten steps give about 0.35. This is arithmetic, not a measurement of this system. So a long task needs a check after each step, saved progress and a person for the doubtful parts.

**5-year-old.** If you can jump one stone without falling most of the time, ten stones in a row is still hard.

## 12. Keyword, vector and hybrid search (`scripts/retrieval_eval.py`)

**Engineer.** BM25 matches words. Vector search matches meaning. Rank fusion joins the two lists without comparing their scores. On this data BM25 beats a small embedding model clearly, because the questions repeat names from the articles. So "use vectors" is a hypothesis to test, not a rule.

**5-year-old.** To find your red sock, "look for red" can work better than "look for something sock-like".

## 13. Structured output (`scripts/schema_eval.py`)

**Engineer.** A program cannot use free text. We ask for JSON, and we check it with a Pydantic model in strict mode. A schema given to the server limits the tokens that the model can write. That fixes the shape, not the truth.

**5-year-old.** A shape-sorter box makes sure a square goes in the square hole. It does not know if it is the right toy.

## 14. Data tests (`data_pipeline/`)

**Engineer.** dbt builds tables from SQL and then runs tests: unique keys, no missing values, every evidence link points to an article. A warning is for a known fact of the raw data; an error stops the build.

**5-year-old.** Before you cook, you check that no egg is missing and none is cracked.

## 15. Compose and Kubernetes (`docker-compose.yml`, `deploy/k8s/`)

**Engineer.** Compose starts the API and its database on one machine. Kubernetes keeps the wanted number of containers alive and uses probes to know when one is ready or stuck. CI applies the manifests to a throwaway cluster. That tests them; it is not production.

**5-year-old.** Compose is setting one table. Kubernetes is a waiter who sets a new plate when one falls.

## 16. A score is only as good as its rule

**Engineer.** The official MultiHop-RAG rule counts an answer as correct when it shares one word with the gold answer. Exact match gives a different order of the three systems here. So report both, and claim no winner when they disagree.

**5-year-old.** If saying one right word wins the sticker, a long answer wins too often.

## 17. Data leakage: the model saw the answers

**Engineer.** An early run here gave the answering model a file that also held the gold answers. Its scores looked better: 38 of 60 instead of 29. The fix is a blind input file, a new run, and the old results marked and kept. Copies of the old numbers then lived on in a page and a website for weeks. So a script in CI now checks each quote against the blind files.

**5-year-old.** If the answer is written on your hand, a high mark does not show that you learned.

## 18. Seeing inside: traces and scores

**Engineer.** A trace is one record of one answer: input, output, tokens and time. A score is a mark on that trace. Langfuse shows both. Its version 4 only appends, so the export asks what is there first and sends only the rest.

**5-year-old.** A scrapbook of every answer, with a sticker for right or wrong. Do not glue the same page twice.

## Five interview questions

1. **Why did you write the agent loop twice?**
   To separate the value of the loop from the value of the framework. `run_plain` and the graph give the same state in a test. So any accuracy change comes from the loop, and the overhead number is the cost of LangGraph.

2. **The agent and the current pipeline use different retrieval. Is the comparison fair?**
   Not for the agent question alone. That is why there is a control: the same pgvector retrieval without an agent. Agent against control isolates the agent. Agent against current pipeline is the product decision.

3. **What can your CI gate not catch?**
   A change in model quality, because CI replays recorded answers. It catches changes in retrieval, prompts, parsing, citations and scoring. A new model needs a new recording and a review of the numbers.

4. **Why is the reranker test split not fully clean?**
   No test question is in training, but the same articles answer many questions. So the report also gives the 35 questions whose evidence sentences training never saw. On those, the fine-tuned model is worse than BM25 in the top 4. It is better only in the order of the results. Say both numbers.

5. **What happens with drift?**
   `/drift` reports it. Nothing retrains by itself. A person checks labelled samples first, because a shift in input does not prove a loss of quality.

# LEARN: the keyword baseline (`scripts/keyword_baseline.py`)

## 18. Always race the simplest thing

**Engineer.** The retrieval claim was checked against two vector systems only. BM25, plain keyword scoring over the same 385-word chunks, gets hit@4 80.1% on the 447 questions that have evidence. Provenant gets 78.8%. The paired bootstrap interval of the difference is -1.3 to +4.0 points, so it is a tie. The news questions name their entities, and exact words are what BM25 is good at.

**5-year-old.** You built a fancy machine to find your sock. Your little brother just looked in the drawer and was as quick.

## 19. Compare equal handfuls

**Engineer.** A saved run keeps only the passages the system used, usually 4 for Provenant and 6 for the vector systems. Its "hits@10" is therefore not a top 10. Giving BM25 ten passages against four makes BM25 look much better than it is. With the same number of passages for each question the two tie again (79.9% and 79.6%).

**5-year-old.** If I may take ten sweets and you may take four, counting who got the red one is not fair.

**Why BM25 and not another check?** It needs no model, no GPU and no database, it runs on the downloaded corpus, and it is the baseline a reviewer asks for first. A dense retriever was already measured.

## Ten interview questions

1. **Does your graph retrieval beat keyword search?** No. It ties on hit@4 and beats vector and reranked RAG.
2. **Then why keep the graph?** For the checked path and the audit log. Say that, not "better search".
3. **What is BM25?** A score that rewards rare query words appearing often in a short passage.
4. **What is a paired bootstrap?** Resample the questions with replacement, keeping both scores of each question together, and see how the difference moves.
5. **Why is an interval that includes zero a tie?** The data does not show which system is ahead.
6. **Why only 447 of 500 questions?** The others have no evidence sentences, so retrieval cannot be scored on them.
7. **Why might BM25 do well on this data?** The questions share names and phrases with the articles.
8. **Where would you expect it to fail?** Paraphrases, synonyms and questions that never name the entity.
9. **How does CI stop the number going stale?** `--check` recomputes it and compares it with the committed file.
10. **What was wrong with your first comparison?** It gave the two systems different numbers of passages.

## Your change (make this one yourself)

Add a **hybrid**: merge the BM25 ranking and the saved Provenant passages with reciprocal rank fusion, keep four, and add its hit@4 and interval to `keyword_baseline.json`. Predict the result before you run it. If it does not beat BM25 alone, write that down.
