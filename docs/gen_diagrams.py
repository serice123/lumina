# -*- coding: utf-8 -*-
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei"]
plt.rcParams["axes.unicode_minus"] = False

from pathlib import Path
OUT = str(Path(__file__).resolve().parent)
NL = chr(10)
def ml(*parts):
    return NL.join(parts)

def setup(title, w=15, h=8.5):
    fig, ax = plt.subplots(figsize=(w, h), dpi=150)
    ax.set_xlim(0, 100); ax.set_ylim(0, 100); ax.axis("off")
    ax.set_title(title, fontsize=18, fontweight="bold", pad=18, color="#1a3a5c")
    fig.patch.set_facecolor("white")
    return fig, ax

def box(ax, x, y, bw, bh, text, fc="#dbeafe", ec="#2563eb", tc="#0f172a", fs=11, lw=1.6):
    p = FancyBboxPatch((x-bw/2, y-bh/2), bw, bh,
                       boxstyle="round,pad=0.008,rounding_size=0.02",
                       linewidth=lw, edgecolor=ec, facecolor=fc, zorder=2)
    ax.add_patch(p)
    ax.text(x, y, text, ha="center", va="center", fontsize=fs, color=tc, zorder=3, linespacing=1.4)
    return p

def arrow(ax, x1, y1, x2, y2, text="", color="#475569", fs=9, rad=0.0, ls="-"):
    a = FancyArrowPatch((x1, y1), (x2, y2), arrowstyle="-|>", mutation_scale=15,
                        linewidth=1.6, color=color, connectionstyle="arc3,rad=" + str(rad),
                        linestyle=ls, zorder=1)
    ax.add_patch(a)
    if text:
        ax.text((x1+x2)/2, (y1+y2)/2 + 2, text, ha="center", va="bottom", fontsize=fs,
                color=color, bbox=dict(facecolor="white", edgecolor="none", pad=0.5), zorder=4)
    return a

def banner(ax, text, y, color="#0f172a", fc="#f1f5f9", fs=11):
    ax.text(50, y, text, ha="center", va="center", fontsize=fs, color=color,
            bbox=dict(boxstyle="round,pad=0.4", facecolor=fc, edgecolor="#94a3b8"), zorder=3)

def save(fig, name):
    fig.savefig(OUT + "\\" + name, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print("saved", name)

# 1 系统总体架构图
fig, ax = setup("图1  系统总体架构图")
box(ax, 50, 90, 62, 10, "Vue 3 + Vite 前端（知识库 / 练习 / 术语 / 错题 / 统计 / 原文侧栏）", fc="#dbeafe", ec="#2563eb", fs=11)
arrow(ax, 50, 85, 50, 78, "REST / JSON")
box(ax, 50, 73, 56, 9, "FastAPI 接口层（参数校验 / 统一响应 / 业务编排）", fc="#e0e7ff", ec="#4f46e5", fs=11)
arrow(ax, 50, 68.5, 50, 62, "调用服务")
box(ax, 50, 57, 80, 10, ml("领域服务层", "文档处理 | 题目生成 | 评分反馈 | 复习队列 | 统计 | TTS | 检索溯源"), fc="#ede9fe", ec="#7c3aed", fs=11)
arrow(ax, 33, 52, 22, 44, "向量+元数据")
arrow(ax, 50, 52, 50, 44, "业务数据")
arrow(ax, 67, 52, 78, 44, "文件")
box(ax, 20, 39, 30, 11, ml("Milvus", "切片向量 + metadata", "doc_id / chunk / page / source"), fc="#dcfce7", ec="#16a34a", fs=10)
box(ax, 50, 39, 30, 11, ml("MySQL", "文档/题目/答题/错题", "术语/单词/任务/统计"), fc="#fef3c7", ec="#d97706", fs=10)
box(ax, 80, 39, 30, 11, ml("本地文件系统", "上传原件", "TTS 音频缓存"), fc="#ffe4e6", ec="#e11d48", fs=10)
box(ax, 50, 20, 62, 10, ml("硅基流动 OpenAI 兼容 API", "LLM | Embedding | Rerank(可选) | TTS"), fc="#cffafe", ec="#0891b2", fs=11)
arrow(ax, 50, 33.5, 50, 25, "模型调用 / 向量化 / 发音")
banner(ax, "浏览器 Web Speech API 负责语音转文字；API Key 仅存环境变量；单用户默认 user_id=1", 8)
save(fig, "01_系统总体架构图.png")

# 2 文档处理流水线
fig, ax = setup("图2  文档处理与入库流水线")
steps = [
    (12, "上传", ml("md/pdf/docx", "图片/视频")),
    (30, "解析", ml("按格式提取文本", "图片OCR 视频转写(P1)")),
    (48, "切分", ml("按标题/段落", "chunk_size+overlap")),
    (66, "向量化", ml("硅基流动", "Embedding")),
    (84, "入库", ml("Milvus 向量", "MySQL 元数据")),
]
cols = ["#dbeafe","#e0e7ff","#ede9fe","#cffafe","#dcfce7"]
ecs  = ["#2563eb","#4f46e5","#7c3aed","#0891b2","#16a34a"]
for i, (x, t, d) in enumerate(steps):
    box(ax, x, 60, 15, 16, ml(t, "", d), fc=cols[i], ec=ecs[i], fs=10)
    if i < len(steps)-1:
        arrow(ax, x+7.5, 60, steps[i+1][0]-7.5, 60)
banner(ax, "解析状态机：uploaded → parsing → parsed → chunked → embedded（失败 → failed / 媒体 → pending_media）", 40, fs=11)
arrow(ax, 84, 52, 84, 34, "入库完成触发")
box(ax, 84, 27, 22, 12, ml("异步生成题目", "qa / fill_blank / choice", "支持暂停 / 重跑 / 删除"), fc="#fef3c7", ec="#d97706", fs=10)
box(ax, 30, 27, 34, 12, ml("metadata 保留", "source / page / chunk_index / doc_id", "供溯源与检索使用"), fc="#f1f5f9", ec="#64748b", fs=10)
banner(ax, "切片哈希 content_hash 用于幂等去重；失败重试 3 次（1s/2s/4s）", 10, fs=10)
save(fig, "02_文档处理流水线.png")

# 3 题目生成状态机
fig, ax = setup("图3  题目生成任务状态机")
nodes = {
    "queued":   (16, 62, "#f1f5f9", "#64748b"),
    "running":  (42, 62, "#dbeafe", "#2563eb"),
    "paused":   (42, 34, "#fef3c7", "#d97706"),
    "completed":(74, 68, "#dcfce7", "#16a34a"),
    "failed":   (74, 44, "#ffe4e6", "#e11d48"),
    "cancelled":(74, 20, "#e2e8f0", "#475569"),
}
for name, (x, y, fc, ec) in nodes.items():
    box(ax, x, y, 22, 11, name, fc=fc, ec=ec, fs=11)
arrow(ax, 27, 62, 31, 62, "调度")
arrow(ax, 53, 62, 63, 66, "全部完成")
arrow(ax, 53, 57, 63, 47, "异常", color="#e11d48")
arrow(ax, 42, 56.5, 42, 40, "pause", color="#d97706")
arrow(ax, 53, 34, 63, 24, "删除文档", color="#475569")
arrow(ax, 31, 34, 16, 56, "retry / 断点续跑", color="#0891b2", rad=0.25)
banner(ax, "progress = processed_chunks / total_chunks；暂停保留已生成题目，重跑从断点继续", 8, fs=10)
save(fig, "03_题目生成状态机.png")

# 4 答题评分闭环
fig, ax = setup("图4  答题、评分与溯源闭环")
box(ax, 12, 70, 18, 12, ml("获取题目", "按范围/题型/错题"), fc="#dbeafe", ec="#2563eb", fs=10)
box(ax, 36, 70, 20, 12, ml("作答", "文字输入", "Web Speech 语音"), fc="#e0e7ff", ec="#4f46e5", fs=10)
box(ax, 62, 70, 22, 12, ml("模型评分", "结构化 JSON", "score/要点/建议"), fc="#ede9fe", ec="#7c3aed", fs=10)
arrow(ax, 21, 70, 26, 70)
arrow(ax, 46, 70, 51, 70)
box(ax, 62, 46, 22, 12, ml("反馈展示", "得分(百分制)", "解析 + 改进建议", "原文出处"), fc="#cffafe", ec="#0891b2", fs=10)
arrow(ax, 62, 64, 62, 52, "返回反馈")
box(ax, 33, 46, 20, 12, ml("低于阈值(60)", "或答错", "→ 错题本"), fc="#ffe4e6", ec="#e11d48", fs=10)
box(ax, 87, 46, 20, 12, ml("点击出处", "原文侧栏高亮", "上下文回看"), fc="#dcfce7", ec="#16a34a", fs=10)
arrow(ax, 51, 46, 43, 46, "错题", color="#e11d48")
arrow(ax, 73, 46, 77, 46, "溯源", color="#16a34a")
box(ax, 55, 22, 76, 11, "闭环：测试 → 发现漏洞 → 回看原文 → 再测试（错题按 1/3/7 天复习队列推送）", fc="#f1f5f9", ec="#94a3b8", fs=11)
arrow(ax, 43, 40, 43, 28, color="#e11d48")
arrow(ax, 97, 40, 97, 28, color="#16a34a")
save(fig, "04_答题评分闭环.png")

# 5 错题复习队列
fig, ax = setup("图5  错题本与简化遗忘曲线复习队列")
box(ax, 50, 88, 40, 10, "答错 / 得分低于阈值 → 进入错题本", fc="#ffe4e6", ec="#e11d48", fs=11)
arrow(ax, 50, 83, 50, 76)
stages = [
    (20, "stage_1", "1 天后复习", "#dbeafe", "#2563eb"),
    (50, "stage_2", "3 天后复习", "#e0e7ff", "#4f46e5"),
    (80, "stage_3", "7 天后复习", "#ede9fe", "#7c3aed"),
]
for x, t, d, fc, ec in stages:
    box(ax, x, 66, 24, 13, ml(t, d), fc=fc, ec=ec, fs=10)
arrow(ax, 32, 66, 38, 66, "答对")
arrow(ax, 62, 66, 68, 66, "答对")
box(ax, 50, 44, 26, 11, ml("mastered", "标记已掌握", "退出队列"), fc="#dcfce7", ec="#16a34a", fs=10)
arrow(ax, 80, 59.5, 58, 50, "答对", color="#16a34a", rad=0.2)
box(ax, 20, 30, 42, 12, ml("任意阶段答错", "wrong_count + 1", "回到 stage_1（次日复习）"), fc="#fef3c7", ec="#d97706", fs=10)
arrow(ax, 32, 59.5, 20, 36, "答错", color="#e11d48", rad=-0.15)
arrow(ax, 62, 59.5, 30, 36, "答错", color="#e11d48", rad=0.15)
banner(ax, "due_only 查询：next_review_at ≤ 当前时间；支持手动移除与标记掌握", 10, fs=10)
save(fig, "05_错题复习队列.png")

# 6 术语单词与 TTS
fig, ax = setup("图6  术语抽取、单词卡与 TTS 发音流程")
box(ax, 50, 86, 46, 10, "知识库切片（Milvus + MySQL）", fc="#dbeafe", ec="#2563eb", fs=11)
arrow(ax, 34, 81, 26, 73, "抽取 AI 术语")
arrow(ax, 66, 81, 74, 73, "抽取英文单词")
box(ax, 26, 68, 30, 12, ml("术语卡", "中文解释 + 出处", "(term)"), fc="#ede9fe", ec="#7c3aed", fs=10)
box(ax, 74, 68, 30, 12, ml("单词卡", "音标 + 释义", "(word)"), fc="#e0e7ff", ec="#4f46e5", fs=10)
box(ax, 26, 44, 30, 12, ml("闪卡模式", "翻面自评", "掌握程度标记"), fc="#dcfce7", ec="#16a34a", fs=10)
box(ax, 74, 44, 30, 12, ml("TTS 发音", "点击播放", "音频文件缓存"), fc="#cffafe", ec="#0891b2", fs=10)
arrow(ax, 26, 62, 26, 50)
arrow(ax, 74, 62, 74, 50)
box(ax, 50, 20, 58, 12, ml("缓存命中 → 直接返回本地 mp3", "缓存未命中 → 调硅基流动 TTS → 写 audio_cache → 返回"), fc="#f1f5f9", ec="#94a3b8", fs=10)
arrow(ax, 74, 38, 60, 26, color="#0891b2")
banner(ax, "缓存按 word_id 或文本 md5 命名，定期清理冷门音频；术语与单词均支持出处溯源", 7, fs=9)
save(fig, "06_术语单词闪卡流程.png")

print("ALL DONE")
