# Job Skill Extraction via LLM-Centric Multi-Module Framework

- **Authors:** Guojing Li, Zichuan Fu, Junyi Li, Faxue Liu, Wenxia Zhou, Yejing Wang, Jingtong Gao, Maolin Wang, Rungen Liu, Wenlin Zhang, Xiangyu Zhao
- **Year:** 2026
- **Venue:** arXiv preprint
- **Publisher:** N/A
- **DOI:** N/A
- **Official URL:** http://arxiv.org/abs/2604.21525v1
- **PDF Status:** Downloaded (539.3 KB)
- **Local PDF:** `research_papers/nlp_resume_parsing/2026_Job_Skill_Extraction_via_LLM_Centric_Multi_Module_Framewor.pdf`

## Abstract

Span-level skill extraction from job advertisements underpins candidate-job matching and labor-market analytics, yet generative large language models (LLMs) often yield malformed spans, boundary drift, and hallucinations, especially with long-tail terms and cross-domain shift. We present SRICL, an LLM-centric framework that combines semantic retrieval (SR), in-context learning (ICL), and supervised fine-tuning (SFT) with a deterministic verifier. SR pulls in-domain annotated sentences and definitions from ESCO to form format-constrained prompts that stabilize boundaries and handle coordination. SFT aligns output behavior, while the verifier enforces pairing, non-overlap, and BIO legality with minimal retries. On six public span-labeled corpora of job-ad sentences across sectors and languages, SRICL achieves substantial STRICT-F1 improvements over GPT-3.5 prompting baselines and sharply reduces invalid tags and hallucinated spans, enabling dependable sentence-level deployment in low-resource, multi-domain settings.
