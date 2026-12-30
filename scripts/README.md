# Runs with the real model

The automated tests use a stand-in AI. These use the real one, against a Scout started with `serve.sh`, and cost a few cents.
The expected answers were written before each run. Most folders keep them and the raw output. `quality_test` and `sample_test`
only print their result, and `restart_test` uses a stand-in AI.
What came out, good and bad: [docs/test-results.md](../docs/test-results.md)

| Folder | What it tries |
|---|---|
| `full_test/` | The big one: 4 jobs, 5 CVs each, from the job to the letter and ask why. Also fairness, repeats, bad CVs |
| `chat_test/` | Four made-up candidates answer the chat |
| `batch_test/` | 30 CVs at once |
| `restart_test/` | Scout and its database stopped in the middle of 30 CVs |
| `sample_test/` | The five CVs of the sample job |
| `cv_test/`, `rules_test/`, `final_test/`, `round_test/` | Smaller runs, made while building each part |
| `quality_test/` | Rules such as "good written English": work counts as proof, self-praise does not |
| `model_test/` | Comparing models before the first line of the app was written |
