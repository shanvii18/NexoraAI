# Catalogue agent evaluation (with RAG as the baseline)

Generated 2026-12-09T19:38:19+00:00 at commit `fcb4f29` · model gemini-3.5-flash-lite · 16 hand-labelled questions · corpus 25 products

| Metric | RAG only | Agent (tools) |
|---|---|---|
| Questions fully correct | 5/16 (31.2%) | 16/16 (100.0%) |
| LLM calls in total | 16 | 54 |
| Median Gemini time per question | 1.39 s | 6.1 s |
| Tool calls per question (mean) | - | 3.06 |
| Runs that hit the step limit | - | 0 |
| Cited ids removed by the grounding check | 0 | 0 |

## By question type (correct / total)

| Type | RAG only | Agent |
|---|---|---|
| aggregate | 1/3 | 3/3 |
| compare | 2/2 | 2/2 |
| count | 0/5 | 5/5 |
| filter | 0/2 | 2/2 |
| multi-step | 0/2 | 2/2 |
| unanswerable | 2/2 | 2/2 |

## Per question

| Id | Question | RAG | Agent | Agent tools used | Failed checks (agent) |
|---|---|---|---|---|---|
| a01 | How many products are in the catalogue? | ✗ | ✓ | count_products → count_products → list_products | - |
| a02 | How many products need human review? | ✗ | ✓ | count_products → list_products | - |
| a03 | Which brand has the most products? | ✗ | ✓ | count_products → list_products | - |
| a04 | Which products are missing a manufacturer name? | ✗ | ✓ | list_products → get_product → get_product | - |
| a05 | Which products have no part number? | ✗ | ✓ | list_products | - |
| a06 | What is the validation status of the lightest pump? | ✗ | ✓ | search_catalogue → compare_products → get_product | - |
| a07 | Compare the weights of the two Orbit Drives motors. Which one is heavier? | ✓ | ✓ | search_catalogue → compare_products | - |
| a08 | How many pumps weigh under 30 kg? | ✗ | ✓ | search_catalogue → get_product → get_product → get_product → get_product → get_product → get_product → get_product → get_product → search_catalogue → get_product → compare_products | - |
| a09 | Which Brightline product is the heaviest? | ✓ | ✓ | search_catalogue → list_products → get_product → get_product → get_product → compare_products | - |
| a10 | How many products have a WARNING status, and which are they? | ✗ | ✓ | count_products → list_products | - |
| a11 | Which manufacturer makes both pumps and a hose? | ✓ | ✓ | search_catalogue → search_catalogue | - |
| a12 | What voltage does the most powerful motor run on? | ✗ | ✓ | search_catalogue → search_catalogue → search_catalogue → compare_products → get_product | - |
| a13 | What is the total stock value of the catalogue? | ✓ | ✓ | - | - |
| a14 | How many Kestrel products are VALID? | ✗ | ✓ | search_catalogue → list_products | - |
| a15 | Which brand has more than one product needing review? | ✗ | ✓ | list_products | - |
| a16 | What is the price of the Torrent transfer pump? | ✓ | ✓ | search_catalogue → get_product → get_product | - |
