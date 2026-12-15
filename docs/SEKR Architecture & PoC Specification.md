# SEKR — Knowledge Platform Integration Architecture & PoC Specification

**版本：** v0.1  
**状态：** Proposed  
**阶段：** Architecture Design / Technology Evaluation  
**日期：** 2026-11-17

---

## 1. 设计目标

### 1.1 背景

SEKR（Software Engineering Knowledge Refinery）负责从软件工程资料中提取、整理、验证和维护结构化工程知识。

随着知识规模增长，需要一个知识消费平台，为工程师和 AI Agent 提供：

- 自然语言知识检索；
- 基于工程事实的问答；
- 跨需求、架构、设计、决策、代码和测试的关联查询；
- 知识来源和证据追踪；
- MCP/API 接入；
- 多项目、多模块的知识访问。

目前 WeKnora 仅处于测试阶段，尚未投入正式使用，因此不将其作为系统架构的既定依赖。

### 1.2 核心设计原则

1. **Knowledge Platform Agnostic**：SEKR 不依赖任何特定 RAG 平台。
2. **Single Source of Truth**：SEKR Knowledge Store 是经过治理的工程知识权威来源。
3. **Separation of Concerns**：知识生产、治理、索引和检索分别负责。
4. **Evidence First**：检索结果必须能够追溯至原始证据。
5. **Incremental Synchronization**：支持增量更新、删除、重建和恢复。
6. **Security by Design**：明确知识访问边界和外部模型数据传输边界。
7. **Replaceability**：更换知识消费平台不影响核心知识模型。
8. **Human Governance**：平台不能自行将候选知识提升为正式工程事实。

---

## 2. 系统职责边界

### 2.1 SEKR：Knowledge Producer

SEKR 负责：

- Document Ingestion；
- Knowledge Extraction；
- Entity / Relationship Management；
- Evidence / Provenance；
- Knowledge Reconciliation；
- Conflict Detection；
- Lifecycle Management；
- Knowledge Validation；
- Knowledge Synthesis；
- Knowledge Publishing。

SEKR 是知识的生产端和权威治理端。

### 2.2 Knowledge Platform：Knowledge Consumer

知识平台负责：

- 文档及知识索引；
- 全文检索；
- 向量检索；
- 混合检索；
- Query Understanding；
- Retrieval Augmentation；
- 用户交互；
- Agent / MCP 接入；
- 检索结果引用展示。

知识平台不是工程事实的权威来源。

### 2.3 LLM Provider

LLM Provider 负责推理和生成。

支持：

- DeepSeek API；
- OpenAI-compatible API；
- 本地部署模型；
- 其他可替换模型服务。

模型供应商与知识平台应当分别配置，不建立相互依赖关系。

---

## 3. 总体架构

```text
                 Engineering Sources
               ┌──────────────────────┐
               │ Git Repositories     │
               │ Markdown Documents   │
               │ Requirements         │
               │ ADRs                 │
               │ Source Code          │
               │ Test Reports         │
               └──────────┬───────────┘
                          │
                          ▼
               ┌──────────────────────┐
               │        SEKR          │
               │                      │
               │  Ingestion           │
               │  Extraction          │
               │  Knowledge Model     │
               │  Evidence            │
               │  Reconciliation      │
               │  Governance          │
               │  Synthesis            │
               └──────────┬───────────┘
                          │
                          ▼
               ┌──────────────────────┐
               │ Canonical Knowledge  │
               │ Store                │
               │                      │
               │ Markdown + YAML     │
               │ JSONL               │
               │ SQLite              │
               │ Git                 │
               └──────────┬───────────┘
                          │
                          ▼
               ┌──────────────────────┐
               │ Publishing Layer     │
               │                      │
               │ Knowledge Export     │
               │ Change Detection     │
               │ Version Management   │
               │ Platform Adapters    │
               └──────────┬───────────┘
                          │
              ┌───────────┼────────────┐
              ▼           ▼            ▼
         WeKnora       RAGFlow       Onyx
              │           │            │
              └───────────┼────────────┘
                          │
                          ▼
               ┌──────────────────────┐
               │ Knowledge Consumers  │
               │                      │
               │ Engineers            │
               │ IDE Agents           │
               │ MCP Clients          │
               │ AI Assistants        │
               └──────────────────────┘
```

### 3.1 核心架构决策

Knowledge Store 与 Knowledge Platform 必须解耦。

不能将某个 RAG 平台的数据库、Chunk ID、Vector ID 或内部数据结构作为 SEKR 的知识标识。

平台内部 ID 只能作为映射关系保存。

---

## 4. Canonical Knowledge Model

### 4.1 知识记录

每条知识记录拥有稳定 ID。

示例：

```yaml
id: ADR-0042

type: ADR

title: H3C Configuration Transaction Strategy

project: network-automation

scope:
  system: hsn-provisioning
  subsystem: h3c-cli

status: ACCEPTED

lifecycle:
  state: ACCEPTED
  effective_from: "2026-10-15"

content:
  summary: >
    H3C provisioning uses command-level error handling
    with configuration commit delay as rollback protection.

source:
  documents:
    - path: docs/Solution-H3CTransaction-202610151600.md
      section: T3
      revision: abc123

evidence:
  - type: TEST_RESULT
    reference: tests/h3c/transaction-rollback

relationships:
  - type: constrains
    target: DES-0018

  - type: implemented_by
    target: IMP-0024

  - type: verified_by
    target: TST-0031

metadata:
  schema_version: "1.0"
  created_at: "2026-11-17T00:00:00Z"
  updated_at: "2026-11-17T00:00:00Z"
```

以上仅为结构示例，不代表实际 ADR 内容已经进入正式知识库。

### 4.2 Knowledge Status

至少区分：

| 状态 | 含义 | 默认发布 |
|---|---|---|
| PROPOSED | 候选知识 | 否 |
| UNDER_REVIEW | 正在审核 | 否 |
| ACCEPTED | 已确认 | 是 |
| IMPLEMENTED | 已实现 | 是 |
| VERIFIED | 已验证 | 是 |
| DEPRECATED | 已废弃 | 按需 |
| SUPERSEDED | 已被替代 | 历史索引 |
| REJECTED | 已拒绝 | 否 |

注意：知识状态是生命周期，不是简单的可信度评分。

例如，一条 ACCEPTED 的架构决策可能尚未 IMPLEMENTED；不能把设计意图误认为实际实现。

### 4.3 发布分级

定义三个发布等级：

**Tier 1 — Authoritative Knowledge**

- 已确认的需求；
- 已接受的 ADR；
- 已批准的架构和设计；
- 已验证的接口契约；
- 已验证的实现和测试事实。

**Tier 2 — Supporting Knowledge**

- 尚未正式批准的设计材料；
- 历史技术分析；
- 参考实现；
- 经过标注的历史记录。

**Tier 3 — Candidate Knowledge**

- LLM 自动抽取候选；
- 尚未确认的关系；
- 冲突记录；
- 未验证的推断。

默认情况下，普通工程问答只检索 Tier 1。

用户明确要求研究历史资料或未确认方案时，才扩展到 Tier 2 / Tier 3，并在回答中明确标记其状态。

---

## 5. Knowledge Publishing Interface

这是整个集成架构最重要的部分。

### 5.1 设计目标

SEKR 不能直接依赖 WeKnora 或 RAGFlow 的专有接口。

需要定义自己的平台无关接口。

```python
class KnowledgePlatformAdapter:

    def connect(self):
        pass

    def health_check(self):
        pass

    def create_collection(self, collection):
        pass

    def upsert_document(self, document):
        pass

    def delete_document(self, document_id):
        pass

    def get_document(self, document_id):
        pass

    def search(self, query, filters=None):
        pass

    def rebuild_collection(self, collection):
        pass
```

这是概念接口，实际实现应定义明确的类型、异常、分页、超时和幂等行为。

### 5.2 Document Publishing Contract

统一发布对象：

```json
{
  "document_id": "ADR-0042",
  "knowledge_type": "ADR",
  "project_id": "network-automation",
  "title": "H3C Configuration Transaction Strategy",
  "status": "ACCEPTED",
  "trust_tier": 1,
  "content": "Markdown content...",
  "metadata": {
    "schema_version": "1.0",
    "source_path": "docs/adr/ADR-0042.md",
    "source_revision": "abc123",
    "updated_at": "2026-11-17T00:00:00Z"
  },
  "relationships": [
    {
      "type": "implemented_by",
      "target": "IMP-0024"
    }
  ],
  "checksum": "sha256:..."
}
```

具体要求：

- `document_id` 在不同平台之间保持一致；
- `checksum` 基于规范化后的发布内容计算；
- 同一 ID 的更新必须幂等；
- 更新失败不能使 SEKR 的权威知识数据回滚；
- 删除必须能够重试；
- 平台端的内部 Chunk ID 不得泄漏为知识主键。

### 5.3 Adapter Capability Discovery

不同平台能力不完全相同。

Adapter 应报告能力：

```yaml
capabilities:
  document_upsert: true
  document_delete: true
  metadata_filter: true
  hybrid_search: true
  keyword_search: true
  vector_search: true
  citation: true
  collection_isolation: true
  incremental_sync: true
  mcp_server: false
  relationship_filtering: false
```

其中 `true` 必须由真实测试证明，不能仅凭产品宣传或接口名称判断。

如果平台不支持某项能力，Adapter 应明确声明，不得静默模拟成功。

### 5.4 不要求所有平台支持所有功能

将接口分为两组：

**Core Capability**

- Health Check；
- Collection Management；
- Upsert；
- Delete；
- Get；
- Search；
- Metadata Filter。

**Extended Capability**

- Hybrid Search；
- Citation；
- Relationship-aware Retrieval；
- MCP；
- Permission-aware Retrieval；
- Rebuild；
- Search Explainability。

第一版必须保证 Core Capability。

---

## 6. Synchronization Architecture

### 6.1 同步模式

采用事件驱动的增量同步。

```text
Knowledge Change
       │
       ▼
Change Detection
       │
       ▼
Publishing Event
       │
       ▼
Outbox / Publishing Queue
       │
       ▼
Platform Adapter
       │
       ▼
Target Platform
       │
       ▼
Sync Verification
       │
       ▼
Update Publishing State
```

### 6.2 事件类型

```text
KNOWLEDGE_CREATED
KNOWLEDGE_UPDATED
KNOWLEDGE_STATUS_CHANGED
KNOWLEDGE_DELETED
RELATIONSHIP_CHANGED
COLLECTION_REBUILT
```

每个事件至少包含：

- event_id；
- knowledge_id；
- event_type；
- knowledge_revision；
- checksum；
- timestamp；
- target_platform；
- retry_count。

### 6.3 Outbox Pattern

不要在知识记录保存过程中直接调用 RAG 平台。

推荐：

1. 保存知识记录；
2. 在同一事务中写入 Publishing Event；
3. 独立 Worker 读取事件；
4. 调用目标平台；
5. 验证发布结果；
6. 更新同步状态。

这样即使目标平台暂时不可用，SEKR 也不会丢失知识变更。

### 6.4 同步状态

```text
PENDING
   │
   ▼
PROCESSING
   │
   ├── SUCCESS
   │
   ├── RETRY
   │
   └── FAILED
```

另外需要：

- 最多重试次数；
- 指数退避；
- Dead Letter Queue；
- 人工重放；
- 全量重建；
- 定期对账。

### 6.5 删除与版本管理

知识删除分为：

- 从权威知识库删除；
- 从目标平台索引删除；
- 作为历史记录保留。

建议正式知识默认使用生命周期状态变更，而不是物理删除。

如果确实需要删除，则产生明确的删除事件，并同步清理所有目标平台的对应索引。

对于已经被 SUPERSEDED 的决策，应保留历史信息，但必须确保普通检索不会把旧决策当作当前生效决策。

---

## 7. Collection Design

建议按项目和知识级别组织 Collection。

示例：

```text
sekr/
  network-automation/
    authoritative/
    supporting/
    candidates/

  game-engine/
    authoritative/
    supporting/
    candidates/
```

实际实现可以使用一个 Collection 加 Metadata Filter，也可以使用多个 Collection。

PoC 必须比较两种模式：

1. Collection 隔离；
2. Metadata 过滤。

重点测试权限隔离、检索准确性、索引维护和部署成本。

### 7.1 Metadata Schema

统一定义：

```yaml
project_id: network-automation

knowledge_id: ADR-0042

knowledge_type: ADR

status: ACCEPTED

trust_tier: 1

system: hsn-provisioning

subsystem: h3c-cli

source_path: docs/adr/ADR-0042.md

source_revision: abc123

schema_version: "1.0"
```

不要将所有关系都转换成文本标签。

关系仍然由 SEKR Knowledge Store 权威管理；平台只需要在检索场景中提供必要的关联信息。

---

## 8. Retrieval Contract

### 8.1 标准检索请求

```json
{
  "query": "How does H3C configuration rollback work?",
  "scope": {
    "project_id": "network-automation",
    "system": "hsn-provisioning"
  },
  "filters": {
    "trust_tier": [1],
    "status": ["ACCEPTED", "IMPLEMENTED", "VERIFIED"]
  },
  "limit": 10
}
```

### 8.2 标准检索响应

```json
{
  "results": [
    {
      "knowledge_id": "ADR-0042",
      "title": "H3C Configuration Transaction Strategy",
      "content": "Retrieved content...",
      "status": "ACCEPTED",
      "trust_tier": 1,
      "score": 0.91,
      "evidence": [
        {
          "source_path": "docs/Solution-H3CTransaction.md",
          "section": "T3",
          "revision": "abc123"
        }
      ]
    }
  ]
}
```

`score` 由检索平台返回时，应标记其来源和含义。不同平台的相关性分数不能直接横向比较。

### 8.3 检索规则

- 优先返回当前有效的权威知识；
- 历史知识必须标记历史状态；
- 冲突知识不能静默合并；
- 无证据时明确回答未找到证据；
- 不允许将候选知识伪装为已确认事实；
- 检索到摘要时，必须支持回到详细知识记录和原始来源。

### 8.4 MCP 设计

第一阶段不要求 SEKR 自己实现完整 MCP Server。

优先评估知识平台现有 MCP 能力。

但需要保留一个平台无关的只读 MCP 方案，作为后备：

```text
search_knowledge
get_knowledge
get_knowledge_evidence
get_related_knowledge
get_knowledge_history
```

MCP 工具只提供只读访问。

正式知识状态的修改、批准和删除必须通过 SEKR Governance 流程完成，不能通过普通问答工具直接操作。

---

## 9. Security Architecture

### 9.1 数据安全

所有服务默认部署在内网。

建议将数据分成三个安全等级：

| 等级 | 内容 | 外部传输 |
|---|---|---|
| Internal | 普通工程知识 | 按策略允许 |
| Confidential | 内部设计、架构、业务信息 | 默认禁止 |
| Restricted | 密钥、凭据、敏感配置 | 禁止 |

### 9.2 LLM Data Boundary

必须区分两个数据出口：

1. SEKR → LLM Provider；
2. Knowledge Platform → LLM Provider。

不能因为 SEKR 已经控制了 LLM 数据传输，就默认知识平台也受到同样控制。

建议：

- 默认禁止发送 Restricted 数据；
- Confidential 数据必须经过明确授权；
- 记录每次外部模型请求的项目、数据分类和模型供应商；
- 密钥和凭据在进入知识索引之前就应脱敏；
- 外部 API Key 仅通过 Secret 管理机制提供。

### 9.3 权限隔离

至少支持：

- Project-level Access；
- Collection-level Access；
- Knowledge-level Access；
- Read-only Retrieval；
- Administrative Publishing。

必须验证用户不能通过改变查询条件访问无权访问的项目知识。

仅在 UI 隐藏知识并不构成安全隔离。

---

## 10. Technology Evaluation

### 10.1 第一批候选

| 产品 | 重点研究方向 | 当前定位 |
|---|---|---|
| WeKnora | MCP、Markdown、增量更新、关系检索 | 综合知识平台 |
| RAGFlow | 文档理解、混合检索、引用、增量更新 | 强文档 RAG |
| AnythingLLM | 易用性、API、资源成本 | 轻量基线 |
| Onyx | 多数据源、权限和企业搜索 | 后续扩展 |

### 10.2 评估原则

不能只根据产品功能列表决定最终选择。

必须使用相同知识数据、相同测试问题和相同验收指标。

同时记录：

- 项目许可证；
- Docker 部署方式；
- CPU / Memory；
- 存储增长；
- 更新和升级成本；
- 备份与恢复方式；
- API 稳定性；
- 数据是否会离开内网；
- 外部依赖和商业功能边界。

许可证审查以实际使用版本和依赖组件为准，不仅看 GitHub 仓库主许可证。

---

## 11. PoC Scope

### 11.1 测试数据集

建议使用 Network Automation 项目作为真实样本。

第一批准备：

| 类别 | 数量目标 |
|---|---:|
| Requirements | 10 |
| Architecture / Design | 10 |
| ADR | 10 |
| Implementation Notes | 10 |
| Test Cases / Results | 10 |
| Historical / Superseded | 5 |
| Conflicting / Candidate | 5 |

目标约 60 条知识记录。

重点覆盖：

- H3C CLI；
- Juniper CLI；
- Palo Alto；
- Configuration Transaction；
- Rollback；
- Error Handling；
- Provisioning Workflow；
- Test Verification。

必须包含真实的源文件、章节、版本和知识关系，不能仅用人工生成的独立摘要替代。

### 11.2 核心测试场景

**Scenario A：基础问答**

问题：

> H3C 配置事务机制是如何工作的？

验收：

- 返回正确 ADR；
- 区分设计与实测结论；
- 提供证据定位；
- 不混入已废弃方案。

**Scenario B：历史决策**

问题：

> H3C 配置事务设计经历了哪些变化？

验收：

- 能找到当前和历史决策；
- 正确展示时间顺序；
- 标记已被替代的结论。

**Scenario C：跨层关联**

问题：

> H3C CLI 命令级错误处理策略由哪些设计、决策和测试支撑？

验收：

- 找到相关 ADR；
- 找到对应设计；
- 找到实现模块；
- 找到验证测试；
- 不编造缺失关系。

**Scenario D：冲突识别**

准备两条互相矛盾的知识记录。

验收：

- 不静默合并；
- 能显示冲突；
- 能识别状态和来源权威性；
- 无法判断时明确说明。

**Scenario E：增量同步**

修改一条 ADR。

验收：

- 只更新相关知识；
- 目标平台旧版本被正确替换；
- 不产生重复条目；
- 更新失败可以重试。

**Scenario F：删除同步**

删除或废弃一条知识。

验收：

- 目标平台不再把它作为当前有效知识返回；
- 历史信息按策略保留；
- 不残留无法识别的孤立 Chunk。

**Scenario G：权限隔离**

准备两个独立项目。

验收：

- A 项目用户不能检索 B 项目受限知识；
- API、MCP 和 UI 的访问策略一致。

**Scenario H：MCP**

使用 MCP Client 检索工程知识。

验收：

- 能搜索知识；
- 能读取详细知识；
- 能获取证据；
- 能查询相关知识；
- 不具备绕过 Governance 的写权限。

---

## 12. Acceptance Criteria

### 12.1 硬性门槛

| 项目 | 验收标准 |
|---|---|
| 数据驻留 | 全部数据保留在授权环境 |
| 稳定 ID | 不因平台变化而改变 |
| 来源追踪 | 100% 重要知识可定位来源 |
| 幂等更新 | 重复发布不产生重复知识 |
| 删除同步 | 删除事件可可靠重放 |
| 状态过滤 | 候选与正式知识正确隔离 |
| 冲突处理 | 不自动覆盖冲突事实 |
| 权限隔离 | 无跨项目越权检索 |
| 失败恢复 | 平台离线后可以恢复同步 |
| 平台替换 | 不需要重建 Canonical Knowledge Store |

任何硬性门槛未通过，不进入正式采用阶段。

### 12.2 质量指标

| 指标 | 目标 |
|---|---:|
| Top-5 Retrieval Recall | ≥ 90% |
| Evidence Citation Accuracy | ≥ 95% |
| Authoritative Knowledge Precision | ≥ 95% |
| Duplicate Knowledge Rate | 0% |
| Cross-project Leakage | 0% |
| Incremental Sync Correctness | 100% |

指标必须基于人工标注的 Ground Truth 测试集计算。

不能直接将不同平台的原始相似度分数作为排名依据。

### 12.3 工程成本

记录：

- 初次部署时间；
- 内存和 CPU 使用；
- 索引占用；
- 100 / 1000 条知识的同步耗时；
- 全量重建耗时；
- 单次查询延迟；
- 升级和备份操作复杂度。

---

## 13. PoC Execution Plan

### Phase 1：统一测试基线

1. 确定 60 条样本知识；
2. 建立统一 Knowledge Export；
3. 制作 30 个左右的人工标注查询问题；
4. 记录每个问题的正确知识 ID 和证据；
5. 固定模型和测试配置。

交付物：

- `poc/dataset/`
- `poc/ground-truth/`
- `poc/questions.yaml`
- `poc/benchmark-config.yaml`

### Phase 2：平台部署

分别部署：

- WeKnora；
- RAGFlow；
- AnythingLLM。

部署时尽可能使用相同硬件资源和相同模型配置。

### Phase 3：Adapter 实现

每个平台实现独立 Adapter：

```text
publishing/
  base.py
  contracts.py
  sync_engine.py
  outbox.py
  adapters/
    weknora.py
    ragflow.py
    anythingllm.py
```

不允许平台特定逻辑进入 Knowledge Model。

### Phase 4：测试与评分

执行第 11 节所有场景。

生成统一报告：

```text
poc/results/
  deployment.md
  sync-tests.json
  retrieval-tests.json
  security-tests.md
  benchmark-report.md
```

### Phase 5：技术决策

最终输出：

`ADR-XXXX — Knowledge Platform Selection`

内容：

- 选型结论；
- 候选平台比较；
- 许可证和部署成本；
- 核心能力测试；
- 未满足需求；
- 风险；
- 未来替换成本。

---

## 14. 推荐项目目录

```text
sekr/
  core/
    knowledge/
    entities/
    relationships/
    evidence/
    provenance/

  ingestion/
  extraction/
  reconciliation/
  synthesis/
  governance/

  publishing/
    base.py
    contracts.py
    sync_engine.py
    outbox.py
    adapters/

  retrieval/
    query.py
    filters.py
    result.py

  mcp/
    server.py
    tools/

  schemas/
    knowledge.schema.json
    publishing.schema.json
    retrieval.schema.json

  config/
    platforms.yaml
    security.yaml

  tests/
    unit/
    integration/
    contract/

  poc/
    dataset/
    ground-truth/
    questions.yaml
    benchmark-config.yaml
    results/

  docs/
    architecture/
    adr/
```

---

## 15. 当前技术决策

### Accepted Design Principles

- SEKR Knowledge Store 是权威知识源。
- RAG 平台属于可替换的消费层。
- 平台 Adapter 负责格式转换、同步和检索适配。
- 知识 ID 由 SEKR 管理。
- 发布采用增量事件和 Outbox。
- MCP 默认只读。
- 知识状态和信任等级由 SEKR 控制。

### Pending Decisions

- 最终采用 WeKnora、RAGFlow 还是其他平台；
- 是否需要独立 MCP Server；
- Collection 与 Metadata Filter 的最终组织方式；
- 是否需要关系感知检索；
- 是否需要多个知识平台并行运行；
- 是否需要独立全文搜索服务。

这些问题必须通过 PoC 决定，而不是提前固化。

---

## 16. 最终架构原则

SEKR 应当拥有自己的知识模型、知识生命周期、证据链和治理机制。

任何外部知识平台都只是一个可替换的知识索引与消费接口。

**SEKR 可以更换 LLM，可以更换 RAG 平台，可以更换向量数据库，但不应该因为更换这些组件而丢失工程知识、知识 ID、关系和历史证据。**

这就是整个集成架构需要保护的核心资产。