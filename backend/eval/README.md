# Accuracy test set

`gold_companies.csv` is what the AI pipeline will be scored against, so every answer in it has to
come from a person. The company, website, country and sector columns are **suggestions** until
someone checks them. A row counts only when `checked_by` and `checked_on` are filled in.

For each row:

1. Open the website. Confirm it is the right company, still trading, and based in that country.
2. Confirm or correct `sector`, using a slug from `migrations/data/sectors.json`. Choose the sector
   the company earns most of its money from.
3. Find the best person for SEPC to contact: head of international business or exports first, then
   head of business development, then the CEO, managing director or founder. Fill in `poc_name`,
   `poc_title` and the page where you read it, `poc_source_url`. If nothing is public, leave all
   three empty and write "no public POC" in `notes`.
4. Put your name in `checked_by` and the date in `checked_on`, like `2027-01-31`.

Do not copy answers from the pipeline or from another AI tool. That would only measure whether the
AI agrees with itself.

The list leans towards well-known Indian companies. Swapping in smaller firms and overseas buyers
that SEPC really deals with will make the score more realistic.

Check the file after editing, from the `backend` folder:

    uv run python -m app.cli check-gold

## Scoring

Use a fresh database, so that nobody's corrections are counted as the AI's work. Then:

    uv run python -m app.cli load-gold     # queues research for the checked rows
    uv run python -m app.worker            # wait until it has finished
    uv run python -m app.cli score-gold

The target is at least 90% for the sector, and for the contact's name and title.
