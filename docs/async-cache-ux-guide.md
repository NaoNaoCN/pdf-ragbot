# 异步处理 + 缓存优化提升用户体验（实战指南）

本文基于当前项目技术栈（`Streamlit + FastAPI + LangChain + Chroma`），总结如何通过“异步化 + 缓存化”降低等待感、提升交互流畅度，并给出可复用的实现细节与排障方法。

## 1. 目标与痛点

### 问题
- 上传 PDF 时，前端同步等待后端完成 `save -> parse -> split -> embed -> index`，用户常等待十几秒到几十秒。
- Inspector 检索链路若未带来源过滤，可能返回无关文档 chunk，造成“知识库污染”感知。
- 后端重复初始化 embedding 与 vectorstore，导致同一 provider 多次请求仍有重复加载开销。

### 方案
- 将上传改为后台任务模型，前端提交后立即返回并轮询状态。
- 将知识库勾选状态（`active_sources`）贯穿到检索接口。
- 在后端增加 embedding 与 Chroma 双缓存，按需懒加载。

### 实现
- 任务接口：`POST /upload_jobs`、`GET /upload_jobs/{job_id}`。
- 过滤接口：`POST /vector_store/search` 支持 `active_sources`。
- 缓存实现：`server/core/vector_database.py` 内 `EMBEDDING_CACHE`、`VECTORSTORE_CACHE`。

### 验证
- 上传提交应立即返回 `job_id`。
- Inspector 在只勾选单文档时，返回 chunk 来源应全部来自该文档。
- 同 provider 连续请求日志应出现 `cache_hit`，不再反复加载模型权重。

## 2. 技术栈与约束

### 问题
- 优化方案必须适配现有项目，不引入大规模基础设施迁移。

### 方案
- 采用单实例、进程内优化为主：后台任务 + HTTP 轮询 + 本地缓存。

### 实现
- 前端：Streamlit（`st.fragment(run_every="2s")` 轮询任务）。
- 后端：FastAPI + LangChain + Chroma 持久化目录。
- 约束：
  - 单实例部署假设。
  - 无分布式队列（如 Celery/Redis）依赖。
  - 取消任务接口保留占位（Phase 1 未实现）。

### 验证
- 重启服务后可继续新任务提交（进行中任务状态丢失属于预期）。
- 无新增外部基础设施依赖。

## 3. 异步处理策略（提升交互流畅度）

### 问题
- 同步上传路径阻塞 UI，体验割裂。

### 方案
- 将上传转为“创建任务 + 后台执行 + 轮询状态”。

### 实现
- 后端：
  - `server/core/upload_jobs.py`：`UploadJobManager`（内存任务表 + 线程锁）。
  - `server/api/routes.py`：
    - `POST /upload_jobs` 创建任务并 `asyncio.create_task(...)` 执行后台处理。
    - `GET /upload_jobs/{job_id}` 查询任务状态。
  - 状态机：`queued -> saving -> parsing -> splitting -> embedding -> indexing -> completed|failed`。
- 前端：
  - `client/components/sidebar.py`：
    - 提交后仅创建任务，不等待处理结束。
    - 使用 `render_upload_job_status` 轮询并展示进度。
    - 处理中禁用重复提交与文档删除。
  - 处理中允许继续使用现有知识库聊天/Inspector。
- 一致性要点：
  - 任务成功后再把 `pending_files` 合并到 `active_sources`。
  - 任务失败仅提示错误，不污染当前可用知识库状态。

### 验证
- 触发上传后应立即可继续交互，不再同步卡住。
- 上传完成后新文件自动进入可选来源。
- 上传失败时不会破坏原有聊天可用状态。

## 4. 缓存策略（降低重复初始化开销）

### 问题
- `get_embeddings()` 与 `load_vectorstore()` 多次调用会重复实例化，造成延迟与资源浪费。

### 方案
- 引入进程内双缓存，采用懒加载 + 精确失效。

### 实现
- 文件：`server/core/vector_database.py`
- 缓存结构：
  - `EMBEDDING_CACHE: dict[str, Embedding]`
  - `VECTORSTORE_CACHE: dict[str, Chroma]`
  - `CACHE_LOCK = threading.RLock()`
- 懒加载：
  - `get_embeddings(provider)`：先查缓存，miss 时初始化并写回。
  - `load_vectorstore(provider)`：先查缓存，miss 时创建 Chroma 并写回。
- 失效策略：
  - `delete_document_chunks` 后调用 `invalidate_vectorstore_cache(provider)`，避免陈旧读。
  - 上传写入统一通过缓存中的 `load_vectorstore(provider)` 对象执行，避免新旧实例并存。
- 启动行为：
  - `initialize_empty_vectorstores()` 只确保目录存在，不主动预热 embedding。
- 可观测日志：
  - `Embedding cache_hit/cache_miss`
  - `Vectorstore cache_hit/cache_miss`

### 验证
- 首次请求出现 `cache_miss`，后续同 provider 出现 `cache_hit`。
- 上传/删除后检索结果与最新库数据一致。

## 5. 端到端调用链与关键代码锚点

### 问题
- 调用链跨前后端，排障时难快速定位。

### 方案
- 按“前端动作 -> API -> 后端函数”串联关键路径。

### 实现
- 上传任务链：
  - `client/components/sidebar.py`（提交）  
  -> `client/utils/api.py:create_upload_job`  
  -> `POST /upload_jobs`  
  -> `server/api/routes.py:run_upload_job`  
  -> `server/core/vector_database.py:upsert_vectorstore_from_pdfs`
- Inspector 检索链：
  - `client/components/inspector.py`（包含 `active_sources` 与 `top_k`）  
  -> `client/utils/api.py:get_vectorstore_similarity_search`  
  -> `POST /vector_store/search`  
  -> `server/core/vector_database.py:find_similar_chunks`
- Chat 检索问答链：
  - `POST /chat`  
  -> `load_vectorstore` + `build_llm_chain`（含 `active_sources` 过滤）

### 验证
- 通过接口日志与返回 metadata `filename` 检查检索来源是否正确。

## 6. 验证与压测清单

### 问题
- 仅功能可用不够，需要验证性能和一致性。

### 方案
- 建立固定检查项覆盖异步、缓存、过滤与并发。

### 实现
- 功能验证：
  - 首次请求：`cache_miss`。
  - 再次同 provider：`cache_hit`。
  - 上传后可立即检索新文档。
  - 删除后不再命中已删文档。
  - Inspector 的 `active_sources` 与 `top_k` 生效。
- 并发验证：
  - 并发 `/vector_store/search` 不出现重复初始化竞态错误。
  - 上传任务运行时，chat/inspector 仍可用。

### 验证
- 保留一组固定 query 进行回归，记录响应时间与命中来源。

## 7. 常见问题与排障

### 问题
- 实际运行中常见异常往往与数据质量、参数传递和环境有关。

### 方案
- 按症状分类并给出定位路径。

### 实现
- 扫描版 PDF 无可提取文本：
  - 现象：上传成功但知识库不出现文件或无有效 chunk。
  - 定位：查看 `document_processor.py` 的“no extractable text”警告。
  - 处理：OCR 兜底（Phase 2）。
- Inspector 污染：
  - 现象：只勾选 A 文档却返回 B 文档 chunk。
  - 定位：检查 `POST /vector_store/search` payload 是否含 `active_sources`。
  - 处理：确保前端透传，后端按 `filename` 过滤。
- 同名文件歧义：
  - 现象：列表展示/写入冲突。
  - 处理：同批次重名拦截或重命名策略。
- 环境与依赖问题：
  - 现象：`ModuleNotFoundError`、模型适配失败。
  - 定位：确认当前虚拟环境与 `requirements.txt` 一致（如 `langchain-openai`）。

### 验证
- 每次问题修复后，回放同一场景，确认日志与返回符合预期。

## 8. 演进路线（Phase 2）

### 问题
- 单实例内存方案在多实例和更大规模下会遇到上限。

### 方案
- 向分布式任务与共享状态升级，同时保留现有 API 兼容。

### 实现
- 任务层：引入 Redis/Celery（或 RQ）替代进程内任务表。
- 状态层：任务状态与进度存入共享存储，支持跨实例查询。
- 交互层：实现真实 cancel（`/upload_jobs/{job_id}/cancel`）。
- 缓存层：增加 TTL/LRU 或 provider 级管理策略。
- 观测层：指标化（任务时延、cache hit ratio、检索耗时、错误率）。

### 验证
- 在多实例部署下复测：任务一致性、状态可见性、性能收益稳定。

