# docs 目录说明

本目录是「复习与学习网页」项目的设计与需求基线，当前版本 v1.0，2026-11-26 创建。

## 文档清单

| 文件 | 作用 |
| --- | --- |
| 需求文档.md | 原始需求的完整整理版，含功能需求编号、页面、接口、验收标准 |
| OpenSpec规范.md | OpenAPI 风格接口契约，含响应结构、错误码、数据模型、任务语义 |
| 数据字典.md | MySQL 表、Milvus collection、文件系统布局、枚举和索引设计 |
| 功能与技术栈补充说明.md | 建议补充的功能与技术栈，标注优先级，供评审决定 |
| gen_diagrams.py | 生成六张流程图的 Python 脚本，依赖 matplotlib 与中文字体 Microsoft YaHei |
| 01_系统总体架构图.png | 前后端、服务层、Milvus / MySQL / 文件系统与硅基流动的总体关系 |
| 02_文档处理流水线.png | 上传、解析、切分、向量化、入库与状态机 |
| 03_题目生成状态机.png | 生成任务 queued / running / paused / completed / failed / cancelled 流转 |
| 04_答题评分闭环.png | 获取题目、作答、评分、反馈、错题与原文溯源的闭环 |
| 05_错题复习队列.png | stage_1 / stage_2 / stage_3 与 mastered 的复习曲线状态流转 |
| 06_术语单词闪卡流程.png | 术语抽取、单词卡、闪卡自评与 TTS 缓存流程 |

## 重新生成图片

在项目根目录执行：

    python docs/gen_diagrams.py

脚本会覆盖同名 PNG。若换机器，需要安装 matplotlib 并提供中文字体；脚本默认使用 Microsoft YaHei。
