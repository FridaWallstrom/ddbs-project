### Explanation/Architecture

The data center runs **two MariaDB DBMSs** (dbms1, dbms2) behind a Flask
application that also uses **Redis** for caching / workload counters.

Fragmentation:

| Table       | dbms1                                    | dbms2                                              |
|-------------|------------------------------------------|----------------------------------------------------|
| user        | region = 'Beijing'                       | region = 'Hong Kong'                               |
| article     | category = 'science'                     | category = 'science' OR category = 'technology'    |
| user_read   | reads of Beijing users (no replica)      | reads of Hong Kong users (no replica)              |
| be_read     | category = 'science' (replicated)        | category = 'science' OR category = 'technology'    |
| popular_rank| temporalGranularity = 'daily'            | temporalGranularity = 'weekly' OR 'monthly'        |

Because **science articles** live on both DBMSs, article queries deduplicate
by `aid` in the application layer. Users and their reads always live on the
same DBMS (determined by `region`).

### Run instructions

```bash
docker compose up --build





python3 build_fragments.py

docker compose down -v
docker compose up -d --build
# Populate derived tables:
curl -X POST http://localhost:5000/admin/derived
# Query:
curl http://localhost:5000/popular/daily