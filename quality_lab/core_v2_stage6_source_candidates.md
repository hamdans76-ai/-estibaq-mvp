# Stage 6 candidate source inventory — 2026-12-22

No dataset downloaded, no texts committed, no permission inferred. Reported counts are from the sources, not verified row counts. None is an established gold standard for Estibaq same-operational-issue pairs.

| Candidate | Source report | Intended use and gate |
| --- | --- | --- |
| Wael Alghamdi, 2023 | [University of Texas at Arlington repository](https://mavmatrix.uta.edu/linguistics_tesol_dissertations/120/) and [Saudi Digital Library](https://drepo.sdl.edu.sa/items/7e40b94c-c110-4ba3-bcc6-d4da9c933892): 12,200 tweets in corpus analysis and 1,000 in pragmatic analysis, Noon customer-care responses. | Most directly relevant for Saudi complaint taxonomy; obtain explicit rights/access and anonymization arrangements, independent semantic pair labels. Real records remain blocked in the lab. |
| Alrefae et al., 2024 | [Article and DOI](https://doi.org/10.14569/IJACSA.2024.0150742): two manually annotated sets of 2,000 product reviews each; aspect-based sentiment. | Candidate for complaint aspect coverage. The open-access article license does not establish permission/access to the entire underlying dataset. Its aspect labels are not same-issue judgments. |
| Sa'7r Saudi irony | [Repository](https://github.com/iwan-rg/Saudi-Dialect-Irony-Dataset): 19,810 tweets (8,089 tagged ironic). Repository license badge CC0-1.0, README says CC BY 4.0. | Candidate for separate sarcasm diagnostic; reconcile license and privacy, verify overlap, no same-issue labels or real ingestion. |
| Synthabase free sample | [Dataset card](https://huggingface.co/datasets/dev-hussein/saudi-arabic-cs-conversations): 100 synthetic customer-service dialogues, Apache-2.0 claimed for sample, topic metadata. | Potential external synthetic diagnostics only. Human-authored independent provenance not established; do not admit to new independent holdout. Full paid collection excluded. |

Next: seek authorization for anonymized real records or a genuinely independent human-authored synthetic sample of at least 200 pairs. Use a private review environment, provenance evidence, two independent reviewers and adjudication. The actual reviewed evaluation size remains zero.

Research-to-function traceability: [Arabic research application note](core_v2_research_application_ar.md). The UTA abstract page explicitly lists CC BY-NC-SA 4.0 for the dissertation; that is not an authorization to use its underlying tweets commercially. No original data ingested.

- [SILMA Arabic-English STS](https://huggingface.co/datasets/silma-ai/silma-arabic-english-sts-dataset-v1.0): now actually downloaded in isolated GitHub Actions at fixed revision, publisher-declared Apache-2.0, 11,512 Arabic-Arabic source rows and 250 selected general sentence similarity pairs. See Stage 6 report, external diagnostic 51086160397. No raw text committed; not Saudi complaint data nor qualifying independent human-reviewed pairs, no training. Arabic annotation provenance and model overlap remain unverified.
