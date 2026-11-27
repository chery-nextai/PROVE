# MySQL and PostgreSQL

Native seeds are database dumps, not SQLite files translated at runtime. The shipped target-dialect candidates are fixed inputs. No translation pipeline is needed or included.

## Prepare isolated services

The preserved seed headers identify MySQL **8.4.0** and PostgreSQL **14.12**. Use isolated instances with those compatible versions for reproduction. SQL import writes tables and can replace existing tables; never point these steps at an existing research or production database. This migration did not import seeds or change any running service.

1. Download seeds using `scripts/download_bird_databases.py --dialect mysql` or `postgresql`. Success: `prove check-data --dataset bird-mysql --deep` (or PostgreSQL) reports all eleven seeds present and hash-correct.
2. Create a separate empty database per `db_id` in the dataset manifest. Success: eleven empty named databases in the dedicated service.
3. Import each `seed.sql.gz` into its corresponding empty database with the matching database client. Examples for one database:

```bash
gzip -dc data/bird-mysql/database/california_schools/seed.sql.gz | mysql -h 127.0.0.1 -u admin -p california_schools
gzip -dc data/bird-postgresql/database/california_schools/seed.sql.gz | psql -h 127.0.0.1 -U admin -d california_schools -v ON_ERROR_STOP=1
```

Success: the import client exits successfully, expected tables exist, and the database matches the publisher seed. Repeat for each named database; importing is never performed by `prove run`.

4. Create a read-only account with schema visibility and SELECT access to the imported tables. Keep the instance free of external writers. Success: that account can SELECT but cannot INSERT/UPDATE/DDL.
5. Configure connections using environment-variable names, not credentials in JSON. Example `configs/connections.example.json` maps `california_schools` to `PROVE_DB_CALIFORNIA_SCHOOLS`; export the matching DSN privately. Add a mapping for every manifest db_id.

```bash
python -m pip install -e '.[native]'
export PROVE_DB_CALIFORNIA_SCHOOLS='mysql://readonly:password@127.0.0.1:3306/california_schools'
prove run --dataset bird-mysql --connections /path/to/private-connections.json --output outputs/mysql
```

Success: metadata and database identity preflight complete, followed by per-question records. The inference call uses the model environment variables described in the main README.

## Integrity and limits

Native execution uses read-only transactions, query validation, statement timeout, streamed result fetch, row limits, and typed in-memory values. Decimal is not rounded into a float for comparison. Secrets are not serialized into manifests or error text.

The CLI fingerprints table contents and session settings before repair and compares them after repair, including when the run fails. Resume verifies the frozen identity again. These checks detect drift; they do not lock out concurrent external writers. Preflight scans can be substantial on large databases and are not counted as per-question repair probes.

Native service smoke validation was completed on 2026-11-26: BIRD MySQL and PostgreSQL, one question each, with Qwen38-27B, Qwen3-14B and Qwen35-9B. Repair and independent official/Chery scoring passed, including pre/post database snapshot checks. This verifies the pipeline, not full benchmark accuracy. See [the live smoke report](temp/generalization-pipeline-smoke-20261126.md) and [generalization commands](../experiments/generalization/README.md).
