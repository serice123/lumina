# 复习与学习网页 OpenSpec 规范

| 项目 | 内容 |
| --- | --- |
| 规范名称 | Study Review Web OpenSpec |
| 版本 | v1.0.0 |
| 日期 | 2026-11-26 |
| 状态 | 待评审 |
| 对应需求 | 需求文档.md v1.0 |

## 1. 规范范围

本规范定义复习与学习网页的 REST API 契约、数据模型、错误码、重试策略与事件语义，作为前端与后端并行开发的接口基准。规范覆盖知识库、练习、术语、错题本、统计、原文检索与 TTS 七组接口。

## 2. 通用约定

### 2.1 基础信息

- 服务基址：http://localhost:8000
- API 前缀：/api
- 协议：HTTP/1.1，JSON 请求与响应，文件上传统 multipart/form-data
- 字符编码：UTF-8
- 时间格式：ISO 8601，带时区，例如 2026-11-26T20:00:00+08:00
- 默认分页：page=1，page_size=20，最大 100

### 2.2 统一响应包装

所有接口返回统一结构：

```json
{
  "code": 0,
  "message": "ok",
  "data": { }
}
```

- code=0 表示成功；非零表示业务错误。
- message 为可直接展示给用户的中文提示。
- data 为业务数据，失败时可为 null。

### 2.3 错误码

| 业务码 | HTTP | 含义 | 处理建议 |
| --- | --- | --- | --- |
| 0 | 200/201 | 成功 | 无 |
| 1001 | 400 | 参数校验失败 | 检查请求参数 |
| 1002 | 404 | 资源不存在 | 检查 id |
| 1003 | 409 | 文档状态冲突 | 刷新状态后重试 |
| 1004 | 413 | 文件过大 | 压缩文件后重传 |
| 1005 | 415 | 不支持的文件格式 | 更换格式 |
| 1006 | 429 | 生成任务并发上限 | 稍后重试 |
| 1007 | 422 | 外部模型调用失败 | 查看任务日志 |
| 1008 | 500 | 内部错误 | 联系管理员 |

### 2.4 状态枚举

- 文档解析状态：uploaded、parsing、parsed、chunked、embedded、failed、pending_media
- 题目生成状态：idle、generating、paused、completed、failed
- 题型：qa、fill_blank、choice
- 生成任务状态：queued、running、paused、completed、failed、cancelled
- 复习阶段：stage_1（1 天）、stage_2（3 天）、stage_3（7 天）、mastered

### 2.5 幂等与重试

1. POST 生成 / 重跑类接口使用 doc_id 幂等键，doc_id 已处于目标状态时不重复创建任务。
2. 外部模型调用失败采用指数退避重试 3 次，间隔 1s / 2s / 4s。
3. 前端轮询文档状态建议 2 秒一次，失败或完成后停止。

## 3. 数据模型 Schema

### 3.1 Document

```json
{
  "id": 1,
  "user_id": 1,
  "filename": "agent-intro.md",
  "format": "md",
  "size_bytes": 20480,
  "uploaded_at": "2026-11-26T20:00:00+08:00",
  "parse_status": "embedded",
  "generation_status": "completed",
  "chunk_count": 42,
  "error_message": null
}
```

### 3.2 Question

```json
{
  "id": 101,
  "user_id": 1,
  "doc_id": 1,
  "chunk_id": "doc_1_chunk_7",
  "type": "qa",
  "stem": "什么是 ReAct 模式？",
  "options": null,
  "answer": "ReAct 将推理与行动结合，模型先推理再调用工具……",
  "analysis": "关键点：推理轨迹、工具调用、观察回灌",
  "source_ref": {"doc_name": "agent-intro.md", "page": 3, "paragraph": 12},
  "is_active": true,
  "created_at": "2026-11-26T20:05:00+08:00"
}
```

### 3.3 AnswerRecord

```json
{
  "id": 201,
  "user_id": 1,
  "question_id": 101,
  "user_answer": "ReAct 是推理加行动",
  "score": 78,
  "is_correct": false,
  "feedback": {"correct_points": [], "missing_points": ["工具调用"], "inaccurate_points": [], "suggestions": ["补充工具调用与观察回灌环节"]},
  "answered_at": "2026-11-26T20:10:00+08:00"
}
```

### 3.4 WrongItem

```json
{
  "id": 301,
  "user_id": 1,
  "question_id": 101,
  "wrong_count": 2,
  "stage": "stage_1",
  "next_review_at": "2026-11-27T20:10:00+08:00",
  "mastered": false,
  "last_wrong_at": "2026-11-26T20:10:00+08:00"
}
```

### 3.5 Term

```json
{
  "id": 401,
  "user_id": 1,
  "name": "ReAct",
  "definition": "一种将推理与行动交替进行的 Agent 框架",
  "source_ref": {"doc_name": "agent-intro.md", "page": 3},
  "created_at": "2026-11-26T20:06:00+08:00"
}
```

### 3.6 Word

```json
{
  "id": 501,
  "user_id": 1,
  "word": "reasoning",
  "phonetic": "/ˈriːzənɪŋ/",
  "meaning": "推理；推断",
  "audio_url": "/api/words/501/audio",
  "created_at": "2026-11-26T20:06:00+08:00"
}
```

## 4. 接口明细

### 4.1 文档接口

#### POST /api/documents

上传文档。Content-Type: multipart/form-data。

请求参数：

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| file | file | 是 | 上传文件，支持 md/pdf/docx/png/jpg/视频 |

响应 201：

```json
{"code":0,"message":"ok","data":{"id":1,"parse_status":"uploaded","generation_status":"idle"}}
```

#### GET /api/documents

查询文档列表。

查询参数：page、page_size、parse_status、generation_status。

#### GET /api/documents/{doc_id}/status

返回解析状态、生成状态、进度百分比、错误信息。

#### POST /api/documents/{doc_id}/generate

触发题目生成。幂等：状态 generating 时返回 1003。

#### POST /api/documents/{doc_id}/pause

暂停生成任务，已生成题目保留。

#### POST /api/documents/{doc_id}/retry

重跑生成任务，跳过已有有效题目或按参数全部重建。

#### DELETE /api/documents/{doc_id}

删除文档、关联切片向量、题目、术语来源引用，保留答题记录用于统计。

### 4.2 练习接口

#### GET /api/questions

查询参数：type、doc_ids（逗号分隔）、difficulty、is_wrong、page、page_size。

#### POST /api/questions/{question_id}/answer

请求体：

```json
{"user_answer":"ReAct 是推理加行动","voice_input":false}
```

响应：包含 answer_id、score、feedback、source_ref、wrong_item_id（若入库）。

### 4.3 题目编辑接口

#### PUT /api/questions/{question_id}

可更新字段：stem、options、answer、analysis、source_ref、is_active。

#### DELETE /api/questions/{question_id}

逻辑删除或物理删除，设置 is_active=false 后不再进入练习。

### 4.4 术语接口

#### GET /api/terms

返回术语列表，支持分页与关键词搜索。

#### GET /api/words

返回英文单词列表。

#### GET /api/words/{word_id}/audio

返回音频文件流，Content-Type: audio/mpeg。缓存命中直接返回本地文件。

### 4.5 错题本接口

#### GET /api/wrong

查询参数：mastered、due_only、page、page_size。due_only=true 时只返回 next_review_at 小于等于当前时间的题目。

#### POST /api/wrong/{id}/master

标记为已掌握，stage=mastered，退出复习队列。

#### DELETE /api/wrong/{id}

移除错题。

### 4.6 统计接口

#### GET /api/stats/accuracy

查询参数：group_by=doc|type|term，doc_id、start_date、end_date。

响应示例：

```json
{"code":0,"message":"ok","data":{"groups":[{"key":"ReAct","total":10,"correct":7,"accuracy":0.7}]}}
```

#### GET /api/stats/weak-points

按错误次数降序返回知识点，支持 top_n 参数。

### 4.7 原文检索接口

#### GET /api/source/{doc_id}

查询参数：page、paragraph、chunk_index、context_radius=1。

返回目标切片及相邻切片，用于侧栏高亮展示。

### 4.8 TTS 接口

#### POST /api/tts

请求体：word_id 或 text、voice、speed。生成音频并写入缓存，返回 audio_url。

## 5. 异步任务与事件语义

### 5.1 解析流水线

1. upload 完成 → parse_status=uploaded
2. 后台任务开始 → parsing
3. 按格式解析为文本 → parsed
4. 按结构切分 → chunked，写入 Milvus 与 MySQL chunk 元数据
5. 向量化完成 → embedded
6. 任一阶段失败 → failed，记录 error_message

### 5.2 题目生成流水线

1. 用户触发或入库后自动触发 → generation_status=generating
2. 按 chunk 逐个生成，维护 progress
3. 暂停 → generation_status=paused，任务状态 paused
4. 重跑 → 重新排队，跳过已有题目或全量重建
5. 完成 → completed
6. 失败 → failed，保留已生成题目

### 5.3 评分流水线

1. 接收 user_answer
2. 构造 Prompt，注入 question.answer 与 source_ref 上下文
3. 调用模型返回结构化 JSON：score、correct_points、missing_points、inaccurate_points、suggestions
4. 写入 answer_records
5. score < 阈值 → 创建或更新 wrong_items
6. 返回反馈与出处

## 6. 前端集成约定

1. 所有请求统一注入 X-User-Id: 1 头，后端读取并校验，默认 1。
2. 400 响应中 code=1001 时展示 message 字段。
3. 语音输入走 Web Speech API，识别文本先填入输入框，不自动提交。
4. 音频播放使用 HTMLAudioElement，src 指向 /api/words/{id}/audio。
5. 原文侧栏通过 query 参数传递 doc_id 与 source_ref，格式：?doc_id=1&page=3&paragraph=12。

## 7. 安全与配置

1. API Key 仅从环境变量读取，禁止写入代码仓库。
2. 上传文件校验扩展名白名单与大小上限，默认 50MB。
3. 文件名做安全化：去路径分隔符、限制长度、重命名存储。
4. 外部模型调用失败记录日志，不向前端暴露堆栈。
5. CORS 允许 http://localhost:5173 与 http://127.0.0.1:5173。

## 8. 版本策略

1. 新增可选字段视为兼容变更，小版本递增。
2. 删除字段或改变语义视为破坏性变更，主版本递增。
3. 前端在响应中遇到未知字段应忽略。

## 附录 A OpenAPI 骨架

```yaml
openapi: 3.0.3
info:
  title: Study Review API
  version: 1.0.0
paths:
  /api/documents:
    get:
      summary: 文档列表
      responses:
        '200':
          description: 成功
    post:
      summary: 上传文档
      requestBody:
        content:
          multipart/form-data:
            schema:
              type: object
              properties:
                file:
                  type: string
                  format: binary
      responses:
        '201':
          description: 创建成功
  /api/questions/{question_id}/answer:
    post:
      summary: 提交答案
      parameters:
        - name: question_id
          in: path
          required: true
          schema:
            type: integer
      responses:
        '200':
          description: 评分完成
  /api/stats/accuracy:
    get:
      summary: 正确率统计
      responses:
        '200':
          description: 成功
```
