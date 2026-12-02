# Research paper: JSONSchemaBench

Prepared 30 November 2026 for the final poster, README and presentation. Discussion draft; no new model evaluation was run for this document.

## Why this is required

The course's [Team Project #3 instructions](https://docs.google.com/document/d/1NLE4GuqujXkItbpAHb54wDboxmj2MFASQwt5MrQBEIc/edit?tab=t.biy2umnhhfoi) require at least one high-quality research paper published within the last three years in the report references, plus a short poster discussion explaining its relevance and influence. The [TP3 rubric](https://docs.google.com/document/d/1NLE4GuqujXkItbpAHb54wDboxmj2MFASQwt5MrQBEIc/edit?tab=t.r1soroj93zm8) assigns 7% to paper selection/discussion, including verbal discussion, and a separate 7% to proper referencing overall.

## Selected paper and scope

[1] Geng, S., Cooper, H., Moskal, M., Jenkins, S., Berman, J., Ranchin, N., West, R., Horvitz, E., & Nori, H. (2025). *JSONSchemaBench: A Rigorous Benchmark of Structured Outputs for Language Models*. arXiv:2501.10868v3. https://doi.org/10.48550/arXiv.2501.10868

[Full text, version cited](https://arxiv.org/html/2501.10868v3) · [Authors' code](https://github.com/guidance-ai/jsonschemabench)

The study evaluates six constrained-decoding frameworks using a collection of 9,558 schemas, commonly described as about 10K. It distinguishes efficiency, support for schema features, and downstream task quality [1, Sections 3–6]. Our main takeaway is an evaluation principle: structural compliance and task correctness need separate evidence. This is our application of the paper's framework to freight extraction.

The cited version is an arXiv research preprint from 2025. A later version was presented at the ICML 2025 ES-FoMo III workshop under a different title; this citation does not describe it as an ICML main-conference paper.

## How it informed our approach: existing evidence

The team's [27 November benchmark notes](../../deliverables/L1-local-model/02-benchmark-notes.md), Sections 2 and 4, already cite JSONSchemaBench and explicitly record borrowing the distinction between format failure and content error. This provides a documented connection to the local-model evaluation. We do not claim it originally inspired every pipeline component.

| Project decision or evaluation question | Evidence in this repository | Relationship to the paper |
|---|---|---|
| Count malformed/schema-invalid output separately from incorrect content | Benchmark notes, Sections 2 and 4 | Documented evaluation influence |
| Check referenced numbers and quoted evidence against the input | `src/freight_lineitems/checks.py` | Project-specific protection beyond checking output shape |
| Check signs and calculate totals deterministically | `src/freight_lineitems/checks.py` and `rollup.py` | Project-specific checks whose effectiveness needs task-level evaluation |
| Keep unresolved or flagged records visible to reviewers | README review workflow; `review_app.py` | Our operational response to remaining uncertainty |

The paper studies token-level constrained decoding. Our tool schemas, submission validation and repair loop are distinct mechanisms. Do not imply that every backend uses grammar-constrained tool arguments, or that this project implements one of the paper's decoding engines.

## Poster text — ready to paste

### Research basis: evaluating structure and meaning separately

JSONSchemaBench (Geng et al., 2025) evaluates structured generation across efficiency, schema coverage and task quality [1]. It informed our local-model evaluation by separating format failures from incorrect content. In our freight workflow, schema validation is supplemented by source-number references, evidence checks and deterministic totals. Flagged and unresolved cases remain visible for human review. These are project-specific safeguards; their effectiveness must be measured on held-out annotated data.

**Reference [1]:** Geng, S., et al. (2025). *JSONSchemaBench: A Rigorous Benchmark of Structured Outputs for Language Models*. arXiv:2501.10868. https://doi.org/10.48550/arXiv.2501.10868

Use the short reference on the poster and the full reference above in the report. Keep [1] next to the research discussion. Renumber consistently if the poster already has other references.

## Presentation script — approximately 45 seconds

We chose JSONSchemaBench because our system needs reliable structured output from language models. The paper distinguishes output structure from downstream task quality. Our team's model-comparison notes explicitly adopt that distinction: we count format failures separately from wrong content. In our application, a well-formed output can still assign a number to the wrong charge or interpret a credit incorrectly. We therefore also check source-number references, supporting text and arithmetic, and provide a human review workflow. Those safeguards are our own implementation; the paper does not establish their accuracy. The completed held-out evaluation reports number-stage and category-stage results separately; post-test category alignment does not independently validate our business definitions.

## 中文讲解及答疑

这篇论文与我们最直接的联系，是帮助我们明确“格式合法”和“业务内容正确”要分开评估。队友 11 月 27 日的模型比较笔记已经记录了这个借鉴，因此有现成依据。

我们的金额来源检查、证据检查、确定性加总和人工审核，是项目自己的实现，不能说成论文提供了这些功能。也不能因为输出符合 JSON 格式，就声称金额一定读对了。

- 为什么选这篇？它研究结构化输出的可靠性，直接对应我们的文本转明细任务；2025 年也满足近三年要求。
- 是否复现论文？没有。我们借鉴评估思路，用自己的业务数据检验系统。
- 是不是用了论文的全部技术？没有；工具参数校验与生成时的约束解码需要区分。
- 能写“已经证明准确”吗？不能。这份材料没有新增最终测试结果，离线演示也不能代替真实模型准确率。

## Handoff and verification

The paper discussion is prepared for insertion into the team's actual poster; this file does not modify or finalize that poster. The presenter should read the paper's introduction and Sections 3–6 and rehearse the script. The completed [validation report](validation_report.en.md) supplies the held-out results. Cite its tested v1.11 system, dataset, model, denominator and limitations; do not extend those results to the v1.12 post-test fix.

Checks for this documentation change: verified course wording, paper identity/full text, pre-existing benchmark citation and the implementation connections above. No runtime code changed; no new software tests were needed. No client rows, annotation files or held-out records were accessed. Status files checked, no change.
