# Chery-SQL gold SQL review

Chery-SQL provides human-reviewed gold SQL for the Spider family and BIRD Mini-Dev. The review materials make annotation decisions inspectable alongside the selected queries. [Browse gold SQL](../evaluation/gold_sql/chery_sql/README.md) · [Explore review trajectories](../trajectories/chery_sql/README.md)

## Datasets and SQL dialects

| Dataset or SQL dialect | Question records | SQL text changes | Custom selections |
| --- | ---: | ---: | ---: |
| Spider dev | 1,034 | 147 | 11 |
| CSpider | 1,034 | 211 | 47 |
| Spider-Syn | 1,034 | 99 | 23 |
| Spider-DK | 535 | 100 | 30 |
| Spider-Realistic | 508 | 61 | 16 |
| BIRD SQLite | 500 | 2 | 0 |
| BIRD MySQL | 500 | 4 | 0 |
| BIRD PostgreSQL | 500 | 4 | 4 |
| **Total** | **5,645** | **628** | **131** |

Counts summarize the source review workbooks. SQL text changes are measured against the workbook official SQL after whitespace normalization; they are not counts of confirmed semantic errors. Corresponding tasks recur across benchmark variants and dialects. Use the current gold files and their manifests when scoring predictions.

## Review process

Model-assisted assessment compares anonymized SQL using the question, context, schema, and execution observations. SQL sources and PROVE traces are hidden at this stage. Human reviewers make the final decisions and may consult both sources and repair traces.

![How to build Chery-SQL for the Spider family and BIRD Mini-Dev](../assets/readme/chery-sql-review.png)

[Paper Figure 3](../assets/readme/chery-construction.png)

The workbooks contain 3,467 populated decision cells, including automatic markers. Blank cells fall back to official SQL; workbook fields alone cannot establish which questions received individual human review.

## Examples

| Case | Annotation issue | Correction |
| --- | --- | --- |
| Spider dev qid 885 | Inner join omits students without friends | Retain every student and count non-null friend keys. |
| Spider dev qid 125 | A text-valued horsepower column is compared directly with a number | Compare numeric horsepower values. |
| Spider dev qid 1028 | A union is used for citizenships shared by two age groups | Use an intersection to require membership in both groups. |

Gold SQL and offline review records are unavailable during repair. Human reviewers may consult PROVE traces when selecting or correcting gold SQL. We also report scores against official gold SQL and TS-SQL-based gold.
