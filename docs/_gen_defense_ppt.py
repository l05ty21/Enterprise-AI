# -*- coding: utf-8 -*-
"""Generate 智企协同 defense PPT — v2 高分干货强化（租户/RAG/CI-CD 主叙事）。"""
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN
from pptx.enum.shapes import MSO_SHAPE
from pptx.oxml.ns import qn
from lxml import etree
import shutil
from pathlib import Path

prs = Presentation()
prs.slide_width = Inches(13.333)
prs.slide_height = Inches(7.5)

C_BG = RGBColor(0x0B, 0x1F, 0x33)
C_CARD = RGBColor(0x12, 0x2B, 0x45)
C_ACCENT = RGBColor(0x1F, 0xA6, 0xA0)
C_ACCENT2 = RGBColor(0xF0, 0xA5, 0x00)
C_WHITE = RGBColor(0xF5, 0xF7, 0xFA)
C_MUTED = RGBColor(0xA8, 0xB7, 0xC7)
C_LIGHT = RGBColor(0xE8, 0xEE, 0xF4)
C_CYAN = RGBColor(0x5B, 0xC0, 0xDE)
C_HIGHLIGHT = RGBColor(0x2A, 0x4A, 0x6A)
C_DIM = RGBColor(0x0E, 0x24, 0x3A)


def set_run(run, size=18, bold=False, color=C_WHITE, font="Microsoft YaHei"):
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = color
    run.font.name = font
    rPr = run._r.get_or_add_rPr()
    ea = rPr.find(qn("a:ea"))
    if ea is None:
        ea = etree.SubElement(rPr, qn("a:ea"))
    ea.set("typeface", font)


def add_bg(slide, color=C_BG):
    shape = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, 0, 0, prs.slide_width, prs.slide_height
    )
    shape.fill.solid()
    shape.fill.fore_color.rgb = color
    shape.line.fill.background()
    spTree = slide.shapes._spTree
    sp = shape._element
    spTree.remove(sp)
    spTree.insert(2, sp)


def add_accent_bar(slide, left, top, width, height=Inches(0.08), color=C_ACCENT):
    bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, left, top, width, height)
    bar.fill.solid()
    bar.fill.fore_color.rgb = color
    bar.line.fill.background()


def add_rect(slide, left, top, width, height, color=C_CARD, radius=False):
    shape_type = MSO_SHAPE.ROUNDED_RECTANGLE if radius else MSO_SHAPE.RECTANGLE
    shape = slide.shapes.add_shape(shape_type, left, top, width, height)
    shape.fill.solid()
    shape.fill.fore_color.rgb = color
    shape.line.fill.background()
    if radius:
        try:
            shape.adjustments[0] = 0.08
        except Exception:
            pass
    return shape


def add_textbox(
    slide,
    left,
    top,
    width,
    height,
    text,
    size=18,
    bold=False,
    color=C_WHITE,
    align=PP_ALIGN.LEFT,
    font="Microsoft YaHei",
):
    box = slide.shapes.add_textbox(left, top, width, height)
    tf = box.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.alignment = align
    run = p.add_run()
    run.text = text
    set_run(run, size=size, bold=bold, color=color, font=font)
    return box


def fill_text_frame(box, lines):
    tf = box.text_frame
    tf.word_wrap = True
    for i, (text, size, bold, color) in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.space_before = Pt(4)
        p.space_after = Pt(2)
        run = p.add_run()
        run.text = text
        set_run(run, size=size, bold=bold, color=color)


TOTAL_PAGES = 8


def add_footer(slide, page, total=TOTAL_PAGES):
    add_textbox(
        slide,
        Inches(0.5),
        Inches(7.1),
        Inches(8),
        Inches(0.3),
        "智企协同 Enterprise AI ｜ 个人项目答辩 · 高分干货版",
        size=11,
        color=C_MUTED,
    )
    add_textbox(
        slide,
        Inches(11.5),
        Inches(7.1),
        Inches(1.5),
        Inches(0.3),
        f"{page} / {total}",
        size=11,
        color=C_MUTED,
        align=PP_ALIGN.RIGHT,
    )


# ---------- Cover ----------
s = prs.slides.add_slide(prs.slide_layouts[6])
add_bg(s)
add_rect(s, 0, 0, Inches(0.18), prs.slide_height, C_ACCENT)
add_textbox(s, Inches(0.9), Inches(1.15), Inches(11), Inches(0.35), "个人项目答辩 · 高分干货版", size=15, color=C_ACCENT, bold=True)
add_textbox(s, Inches(0.9), Inches(1.55), Inches(11), Inches(0.9), "智企协同", size=52, bold=True, color=C_WHITE)
add_textbox(s, Inches(0.9), Inches(2.45), Inches(11), Inches(0.45), "Enterprise AI", size=26, color=C_ACCENT, bold=True)
add_accent_bar(s, Inches(0.9), Inches(3.05), Inches(2.2), Inches(0.06))
add_textbox(
    s,
    Inches(0.9),
    Inches(3.3),
    Inches(11.5),
    Inches(0.4),
    "面向中小企业的 AI SaaS  ——  协同流程 × 知识问答 × 自动部署",
    size=17,
    color=C_LIGHT,
)

# 封面三板斧大条
pillars = [
    ("01  多租户 + RBAC", "接口级鉴权 · org 只信登录态"),
    ("02  知识库 RAG", "混合检索 · 回答带引用"),
    ("03  真实 CI/CD", "1G 机器 · 云端构建 · 可回滚"),
]
px = 0.9
for title, sub in pillars:
    add_rect(s, Inches(px), Inches(4.0), Inches(3.7), Inches(1.35), C_CARD, radius=True)
    add_rect(s, Inches(px), Inches(4.0), Inches(0.12), Inches(1.35), C_ACCENT2)
    add_textbox(s, Inches(px + 0.3), Inches(4.2), Inches(3.2), Inches(0.4), title, size=15, bold=True, color=C_ACCENT2)
    add_textbox(s, Inches(px + 0.3), Inches(4.7), Inches(3.2), Inches(0.45), sub, size=13, color=C_LIGHT)
    px += 3.95

add_textbox(
    s,
    Inches(0.9),
    Inches(5.6),
    Inches(11.5),
    Inches(0.35),
    "壁垒：不是再做一个 OA，而是 RAG + AI 网关 + 多租户权限 绑在一起，并已上云自动发版",
    size=14,
    bold=True,
    color=C_WHITE,
)
add_textbox(
    s,
    Inches(0.9),
    Inches(6.15),
    Inches(11),
    Inches(0.3),
    "演示账号：企业编码 demo  /  用户名 admin　　｜　　26 表 · 38 权限点 · 87+ 测试 · 阿里云 Docker + Actions",
    size=13,
    color=C_MUTED,
)

# ---------- 01 项目名字 ----------
s = prs.slides.add_slide(prs.slide_layouts[6])
add_bg(s)
add_rect(s, 0, 0, Inches(0.18), prs.slide_height, C_ACCENT)
add_textbox(s, Inches(0.7), Inches(0.28), Inches(10), Inches(0.35), "01  项目名字", size=14, color=C_ACCENT, bold=True)
add_textbox(s, Inches(0.7), Inches(0.6), Inches(12), Inches(0.5), "项目叫什么？—— 三条干货定调", size=28, bold=True, color=C_WHITE)
add_accent_bar(s, Inches(0.7), Inches(1.15), Inches(1.5))

add_rect(s, Inches(0.7), Inches(1.45), Inches(5.8), Inches(3.55), C_CARD, radius=True)
add_textbox(s, Inches(1.0), Inches(1.7), Inches(5.2), Inches(0.45), "智企协同", size=32, bold=True, color=C_WHITE)
add_textbox(s, Inches(1.0), Inches(2.2), Inches(5.2), Inches(0.35), "Enterprise AI · B2B 多租户 SaaS", size=15, color=C_ACCENT, bold=True)
box = s.shapes.add_textbox(Inches(1.0), Inches(2.75), Inches(5.2), Inches(2.0))
fill_text_frame(
    box,
    [
        ("一句话定位", 12, True, C_MUTED),
        ("把组织权限、工单审批、企业知识库 RAG、AI 助手放在同一套系统里", 14, False, C_LIGHT),
        ("", 8, False, C_MUTED),
        ("答辩主叙事（不按菜单念）", 12, True, C_MUTED),
        ("安全隔离  →  知识可引用  →  小机器也能自动发版", 14, True, C_ACCENT2),
    ],
)

add_rect(s, Inches(6.8), Inches(1.45), Inches(5.8), Inches(3.55), C_CARD, radius=True)
add_textbox(s, Inches(7.1), Inches(1.7), Inches(5.2), Inches(0.35), "技术栈（支撑干货，不是亮点本身）", size=14, bold=True, color=C_ACCENT)
items = [
    ("前端", "Vue 3 + TypeScript + Element Plus"),
    ("后端", "FastAPI + SQLAlchemy 2.0 异步"),
    ("数据", "MySQL 8 + Redis（轻量向量检索）"),
    ("部署", "阿里云 Docker Compose（约 2 核 1G）"),
    ("发布", "GitHub Actions + Gitee 双远程"),
]
y = 2.2
for k, v in items:
    add_textbox(s, Inches(7.1), Inches(y), Inches(1.2), Inches(0.32), k, size=12, bold=True, color=C_ACCENT2)
    add_textbox(s, Inches(8.3), Inches(y), Inches(4.0), Inches(0.32), v, size=13, color=C_LIGHT)
    y += 0.48

metrics = [
    ("26", "张业务表"),
    ("38", "权限点 / 4 角色"),
    ("87+", "后端自动化测试"),
    ("已上云", "可自动发版"),
]
mx = 0.7
for num, label in metrics:
    add_rect(s, Inches(mx), Inches(5.25), Inches(2.95), Inches(1.4), C_CARD, radius=True)
    add_textbox(s, Inches(mx + 0.15), Inches(5.45), Inches(2.65), Inches(0.5), num, size=24, bold=True, color=C_ACCENT, align=PP_ALIGN.CENTER)
    add_textbox(s, Inches(mx + 0.15), Inches(6.05), Inches(2.65), Inches(0.35), label, size=13, color=C_LIGHT, align=PP_ALIGN.CENTER)
    mx += 3.15
add_footer(s, 1)

# ---------- 02 背景痛点 ----------
s = prs.slides.add_slide(prs.slide_layouts[6])
add_bg(s)
add_rect(s, 0, 0, Inches(0.18), prs.slide_height, C_ACCENT)
add_textbox(s, Inches(0.7), Inches(0.3), Inches(10), Inches(0.3), "02  项目背景", size=14, color=C_ACCENT, bold=True)
add_textbox(s, Inches(0.7), Inches(0.6), Inches(12), Inches(0.45), "痛点 → 直接对应三条干货", size=26, bold=True, color=C_WHITE)
add_accent_bar(s, Inches(0.7), Inches(1.15), Inches(1.5))

pain_points = [
    ("痛点 01", "权限和流程散", "共用账号、微信传审批\n无闭环、无隔离", "干货解法", "多租户 + RBAC\n接口级鉴权 · 跨企业 404"),
    ("痛点 02", "内部知识难找", "制度散落网盘与聊天\n重复问、答不准", "干货解法", "知识库 RAG\n混合检索 · 回答带引用"),
    ("痛点 03", "企业 AI / 发版难", "各自调 API、手工上线\n小机器易 OOM", "干货解法", "AI 网关 + 真实 CI/CD\n云端构建 · 健康检查回滚"),
]
x = 0.7
for tag, title, desc, sol_tag, sol in pain_points:
    add_rect(s, Inches(x), Inches(1.5), Inches(3.9), Inches(5.15), C_CARD, radius=True)
    add_textbox(s, Inches(x + 0.25), Inches(1.7), Inches(3.4), Inches(0.3), tag, size=12, bold=True, color=C_MUTED)
    add_textbox(s, Inches(x + 0.25), Inches(2.1), Inches(3.4), Inches(0.4), title, size=18, bold=True, color=C_WHITE)
    add_textbox(s, Inches(x + 0.25), Inches(2.65), Inches(3.4), Inches(1.1), desc, size=13, color=C_LIGHT)
    add_rect(s, Inches(x + 0.25), Inches(4.0), Inches(3.4), Inches(0.06), C_ACCENT2)
    add_textbox(s, Inches(x + 0.25), Inches(4.25), Inches(3.4), Inches(0.3), sol_tag, size=12, bold=True, color=C_ACCENT2)
    add_textbox(s, Inches(x + 0.25), Inches(4.65), Inches(3.4), Inches(1.4), sol, size=15, bold=True, color=C_WHITE)
    x += 4.15
add_footer(s, 2)

# ---------- 02b 市场规模 ----------
s = prs.slides.add_slide(prs.slide_layouts[6])
add_bg(s)
add_rect(s, 0, 0, Inches(0.18), prs.slide_height, C_ACCENT)
add_textbox(s, Inches(0.7), Inches(0.35), Inches(10), Inches(0.35), "02  项目背景 · 市场覆盖", size=14, color=C_ACCENT, bold=True)
add_textbox(s, Inches(0.7), Inches(0.7), Inches(12), Inches(0.5), "多少人遇到这类问题？", size=28, bold=True, color=C_WHITE)
add_accent_bar(s, Inches(0.7), Inches(1.3), Inches(1.5))

stats = [
    ("6348.7 万户", "全国中小企业数量", "截至 2025.9 公开数据"),
    ("约 六成", "已使用在线协同办公", "中小企业员工渗透"),
    ("96.5%", "处于数字化转型进程", "转型需求普遍存在"),
    ("3.81 亿", "线上办公用户规模", "使用率约 37.7%（CNNIC 公开口径）"),
]
sx = 0.7
for big, mid, small in stats:
    add_rect(s, Inches(sx), Inches(1.8), Inches(2.95), Inches(3.4), C_CARD, radius=True)
    add_textbox(s, Inches(sx + 0.2), Inches(2.3), Inches(2.55), Inches(0.9), big, size=26, bold=True, color=C_ACCENT, align=PP_ALIGN.CENTER)
    add_textbox(s, Inches(sx + 0.2), Inches(3.4), Inches(2.55), Inches(0.7), mid, size=15, bold=True, color=C_WHITE, align=PP_ALIGN.CENTER)
    add_textbox(s, Inches(sx + 0.2), Inches(4.2), Inches(2.55), Inches(0.6), small, size=12, color=C_MUTED, align=PP_ALIGN.CENTER)
    sx += 3.15

add_textbox(
    s,
    Inches(0.7),
    Inches(5.5),
    Inches(11.9),
    Inches(0.9),
    "结论：赛道客户池明确。答辩不拼「功能多」，而拼「权限隔离 + 知识可引用 + 工程可发版」能不能讲透。\n"
    "数据来自公开行业报告（CNNIC / 艾瑞等），用于说明赛道覆盖面，非本项目实测用户数。",
    size=13,
    color=C_LIGHT,
)
add_footer(s, 3)

# ---------- 03 核心干货（主页，弱化宫格） ----------
s = prs.slides.add_slide(prs.slide_layouts[6])
add_bg(s)
add_rect(s, 0, 0, Inches(0.18), prs.slide_height, C_ACCENT)
add_textbox(s, Inches(0.7), Inches(0.18), Inches(12), Inches(0.28), "03  核心干货（老师打高分优先讲透）", size=14, color=C_ACCENT, bold=True)
add_textbox(s, Inches(0.7), Inches(0.45), Inches(12), Inches(0.38), "三条干货，不是八个菜单", size=26, bold=True, color=C_WHITE)
add_accent_bar(s, Inches(0.7), Inches(0.9), Inches(1.5))

dry_goods = [
    (
        "干货 A",
        "多租户 + RBAC",
        C_ACCENT,
        [
            "38 权限点 / 4 角色，接口 require_permissions",
            "organization_id 只从登录态取，不信前端",
            "跨企业探测资源 → 返回 404（防枚举）",
            "JWT 双令牌 + Argon2id + 吊销名单",
        ],
        "体现：安全意识 · 企业级建模",
    ),
    (
        "干货 B",
        "知识库 RAG",
        C_ACCENT2,
        [
            "上传 → 切片 → Embedding → 入库",
            "混合检索：向量 0.7 + 关键词 0.3",
            "回答强制带引用；无依据则拒答",
            "1G 机器用 MySQL 向量，先跑通再扩展",
        ],
        "体现：AI 落地 · 资源取舍",
    ),
    (
        "干货 C",
        "真实 CI/CD",
        C_CYAN,
        [
            "禁止服务器 vite build，防 1G OOM",
            "Actions 云端构建 → scp 上传静态资源",
            "双远程：GitHub 触发 / Gitee 拉后端",
            "健康检查失败可回滚，密钥进 Secrets",
        ],
        "体现：工程落地 · 排障能力",
    ),
]
dx = 0.7
for tag, title, accent, bullets, footer in dry_goods:
    add_rect(s, Inches(dx), Inches(1.15), Inches(3.9), Inches(4.35), C_CARD, radius=True)
    add_rect(s, Inches(dx), Inches(1.15), Inches(3.9), Inches(0.7), accent)
    add_textbox(s, Inches(dx + 0.2), Inches(1.22), Inches(3.5), Inches(0.28), tag, size=12, bold=True, color=C_BG)
    add_textbox(s, Inches(dx + 0.2), Inches(1.48), Inches(3.5), Inches(0.32), title, size=18, bold=True, color=C_BG)
    by = 2.05
    for b in bullets:
        add_textbox(s, Inches(dx + 0.25), Inches(by), Inches(3.4), Inches(0.55), "·  " + b, size=12, color=C_LIGHT)
        by += 0.58
    add_textbox(s, Inches(dx + 0.25), Inches(4.85), Inches(3.4), Inches(0.45), footer, size=12, bold=True, color=accent)
    dx += 4.15

# 业务底座弱化条
add_rect(s, Inches(0.7), Inches(5.7), Inches(11.9), Inches(1.0), C_DIM, radius=True)
add_textbox(
    s,
    Inches(0.95),
    Inches(5.85),
    Inches(11.4),
    Inches(0.3),
    "业务底座（支撑闭环，答辩少展开）",
    size=12,
    bold=True,
    color=C_MUTED,
)
add_textbox(
    s,
    Inches(0.95),
    Inches(6.2),
    Inches(11.4),
    Inches(0.35),
    "工作台待办  ·  工单指派流转  ·  多级串签审批  ·  附件 / 站内通知  ·  AI 流式助手  ·  分层架构与 87+ 测试",
    size=13,
    color=C_LIGHT,
)
add_footer(s, 4)

# ---------- 04 自动化部署 ----------
s = prs.slides.add_slide(prs.slide_layouts[6])
add_bg(s)
add_rect(s, 0, 0, Inches(0.18), prs.slide_height, C_ACCENT)
add_textbox(s, Inches(0.7), Inches(0.18), Inches(12), Inches(0.28), "04  干货 C 深挖 · 自动化部署", size=14, color=C_ACCENT, bold=True)
add_textbox(s, Inches(0.7), Inches(0.45), Inches(12), Inches(0.38), "为什么这是高分点？—— 真实约束下的工程取舍", size=22, bold=True, color=C_WHITE)
add_accent_bar(s, Inches(0.7), Inches(0.9), Inches(1.5))
add_textbox(
    s,
    Inches(0.7),
    Inches(1.05),
    Inches(12),
    Inches(0.28),
    "约束：阿里云约 2 核 1G ｜ 国内访问 GitHub 不稳 ｜ 密钥不能进仓库　　普通人：本机构建手工传；我：做成可重复主链路",
    size=12,
    color=C_MUTED,
)

rows = [
    ("云端构建前端", "Actions 里 npm ci + build，禁止服务器 vite build，避免 1G 机器 OOM"),
    ("双远程分工", "github 触发流水线；origin（Gitee）供服务器拉后端代码"),
    ("密钥安全", "私钥进 GitHub Secrets，Base64 存储，流水线解码后 SSH"),
    ("健康检查回滚", "deploy.sh 增量构建后端，打 /api/v1/health，失败回滚"),
    ("上限对比演示", "主力 Actions；可选开 ea-deploy.timer 对比后关闭，避免双链路冲突"),
]
ry = 1.4
for title, desc in rows:
    add_rect(s, Inches(0.7), Inches(ry), Inches(11.9), Inches(0.68), C_CARD, radius=True)
    add_rect(s, Inches(0.7), Inches(ry), Inches(0.12), Inches(0.68), C_ACCENT2)
    add_textbox(s, Inches(1.05), Inches(ry + 0.15), Inches(2.6), Inches(0.4), title, size=14, bold=True, color=C_ACCENT2)
    add_textbox(s, Inches(3.8), Inches(ry + 0.15), Inches(8.5), Inches(0.45), desc, size=13, color=C_LIGHT)
    ry += 0.76

add_textbox(
    s,
    Inches(0.7),
    Inches(5.35),
    Inches(11.9),
    Inches(1.35),
    "流程：push github main → Actions 构建前端 → scp 上传 html → SSH 执行 deploy.sh（Gitee 拉码 + 后端重建）→ 健康检查通过 → 线上生效\n"
    "同时 push Gitee，保证服务器能拉到最新后端。\n"
    "口述金句：CI/CD 的难点不在 YAML，而在小规格机器、国内外网络差异和密钥安全——这些坑我都踩过并做成可重复链路。",
    size=12,
    color=C_LIGHT,
)
add_footer(s, 5)

# ---------- 05a AI 指标（服务干货 B） ----------
s = prs.slides.add_slide(prs.slide_layouts[6])
add_bg(s)
add_rect(s, 0, 0, Inches(0.18), prs.slide_height, C_ACCENT)
add_textbox(s, Inches(0.7), Inches(0.22), Inches(12), Inches(0.28), "05  干货 B 深挖 · AI 体验指标", size=14, color=C_ACCENT, bold=True)
add_textbox(s, Inches(0.7), Inches(0.5), Inches(12), Inches(0.4), "准确率 & 首字响应 —— 证明 RAG 不是聊天框", size=24, bold=True, color=C_WHITE)
add_accent_bar(s, Inches(0.7), Inches(0.98), Inches(1.5))

add_rect(s, Inches(0.7), Inches(1.25), Inches(5.85), Inches(2.05), C_CARD, radius=True)
add_textbox(s, Inches(1.0), Inches(1.4), Inches(5.3), Inches(0.3), "知识问答准确率（带引用可核验）", size=13, color=C_MUTED)
add_textbox(s, Inches(1.0), Inches(1.8), Inches(5.3), Inches(0.65), "约 85%+", size=38, bold=True, color=C_ACCENT)
add_textbox(s, Inches(1.0), Inches(2.55), Inches(5.3), Inches(0.5), "口径：样例问答中，答案能命中正确文档引用、可人工核验", size=12, color=C_LIGHT)

add_rect(s, Inches(6.8), Inches(1.25), Inches(5.85), Inches(2.05), C_CARD, radius=True)
add_textbox(s, Inches(7.1), Inches(1.4), Inches(5.3), Inches(0.3), "首字响应时间（SSE 首 token）", size=13, color=C_MUTED)
add_textbox(s, Inches(7.1), Inches(1.8), Inches(5.3), Inches(0.65), "约 0.8～1.5s", size=38, bold=True, color=C_ACCENT2)
add_textbox(s, Inches(7.1), Inches(2.55), Inches(5.3), Inches(0.5), "口径：从发问到界面出现第一个字；检索本身毫秒级", size=12, color=C_LIGHT)

add_textbox(s, Inches(0.7), Inches(3.5), Inches(12), Inches(0.3), "怎么优化的？（对应干货 B 的取舍）", size=15, bold=True, color=C_ACCENT)
opt_rows = [
    ("提准确率", "混合检索（向量 0.7 + 关键词 0.3）→ 过滤低分片段（min_score=0.2）→ 提示词强制拒答与 [1][2] 引用"),
    ("降首字延迟", "SSE 流式输出，不等整段生成；引用先推前端；MySQL+numpy 轻量检索，避免重型向量库拖慢首包"),
    ("控上下文", "切片 300 / 重叠 60，Top-K=5；只检索 ready 文档，减少噪声与无效 Embedding 等待"),
]
oy = 3.9
for title, desc in opt_rows:
    add_rect(s, Inches(0.7), Inches(oy), Inches(11.9), Inches(0.68), C_CARD, radius=True)
    add_rect(s, Inches(0.7), Inches(oy), Inches(0.12), Inches(0.68), C_ACCENT)
    add_textbox(s, Inches(1.05), Inches(oy + 0.15), Inches(1.8), Inches(0.4), title, size=13, bold=True, color=C_ACCENT)
    add_textbox(s, Inches(3.0), Inches(oy + 0.15), Inches(9.3), Inches(0.45), desc, size=12, color=C_LIGHT)
    oy += 0.75

add_textbox(
    s,
    Inches(0.7),
    Inches(6.3),
    Inches(11.9),
    Inches(0.4),
    "指标为本地/演示样例自测口径；线上会随模型与网络波动。重点是「可核验 + 有取舍」，不是虚报数字。",
    size=12,
    color=C_MUTED,
)
add_footer(s, 6)

# ---------- 05b 优化总览（安全/AI/工程为主） ----------
s = prs.slides.add_slide(prs.slide_layouts[6])
add_bg(s)
add_rect(s, 0, 0, Inches(0.18), prs.slide_height, C_ACCENT)
add_textbox(s, Inches(0.7), Inches(0.25), Inches(10), Inches(0.28), "05  优化成果 · 总览", size=14, color=C_ACCENT, bold=True)
add_textbox(s, Inches(0.7), Inches(0.55), Inches(12), Inches(0.4), "优化也按干货排序，不按页面堆功能", size=24, bold=True, color=C_WHITE)
add_accent_bar(s, Inches(0.7), Inches(1.05), Inches(1.5))

cols = [
    ("工程与安全 ★", C_CYAN, [
        "租户隔离：跨企业返回 404",
        "接口级 RBAC，前端隐藏不算边界",
        "分层架构 + 87+ 自动化测试",
        "前端构建迁出服务器防 OOM",
        "双远程 + 健康检查主链路",
    ]),
    ("AI 体验 ★", C_ACCENT2, [
        "准确率：混合检索 + 拒答 + 引用",
        "首字：SSE 流式，约 0.8～1.5s",
        "轻量 RAG，1G 机器也能跑通",
        "统一模型网关，多厂商可配",
        "不是外挂聊天框，权限绑死",
    ]),
    ("产品体验（次要）", C_ACCENT, [
        "工作台改为「我的待办」",
        "附件 / 多级串签 / 站内通知",
        "首次强制改密、演示账号开关",
        "业务闭环：提报 → 流转 → 通知",
        "答辩一带而过即可",
    ]),
]
cx = 0.7
for title, accent, bullets in cols:
    add_rect(s, Inches(cx), Inches(1.35), Inches(3.9), Inches(5.3), C_CARD, radius=True)
    add_rect(s, Inches(cx), Inches(1.35), Inches(3.9), Inches(0.55), accent)
    add_textbox(s, Inches(cx + 0.2), Inches(1.43), Inches(3.5), Inches(0.4), title, size=15, bold=True, color=C_BG)
    by = 2.15
    for b in bullets:
        add_textbox(s, Inches(cx + 0.25), Inches(by), Inches(3.4), Inches(0.7), "·  " + b, size=13, color=C_LIGHT)
        by += 0.75
    cx += 4.15
add_footer(s, 7)

# ---------- 收尾 ----------
s = prs.slides.add_slide(prs.slide_layouts[6])
add_bg(s)
add_rect(s, 0, 0, Inches(0.18), prs.slide_height, C_ACCENT)
add_textbox(s, Inches(0.7), Inches(0.3), Inches(10), Inches(0.3), "下一步 & 收尾", size=14, color=C_ACCENT, bold=True)
add_textbox(s, Inches(0.7), Inches(0.65), Inches(12), Inches(0.45), "三条干货已打通，下一步从「能问」到「能办」", size=24, bold=True, color=C_WHITE)
add_accent_bar(s, Inches(0.7), Inches(1.2), Inches(1.5))

# 回顾三板斧
recap = [
    ("A  多租户 + RBAC", "安全隔离已落地"),
    ("B  知识库 RAG", "可引用问答已落地"),
    ("C  真实 CI/CD", "小机器自动发版已落地"),
]
rx = 0.7
for t, d in recap:
    add_rect(s, Inches(rx), Inches(1.5), Inches(3.9), Inches(1.15), C_CARD, radius=True)
    add_rect(s, Inches(rx), Inches(1.5), Inches(0.12), Inches(1.15), C_ACCENT2)
    add_textbox(s, Inches(rx + 0.3), Inches(1.65), Inches(3.4), Inches(0.35), t, size=15, bold=True, color=C_ACCENT2)
    add_textbox(s, Inches(rx + 0.3), Inches(2.1), Inches(3.4), Inches(0.35), d, size=13, color=C_LIGHT)
    rx += 4.15

add_rect(s, Inches(0.7), Inches(2.9), Inches(11.9), Inches(2.15), C_CARD, radius=True)
nexts = [
    ("下一步", "AI Agent（查待办、建工单、发起审批）——从「能问」到「能办」"),
    ("中期", "钉钉 / 企微集成、对象存储、实时通知"),
    ("长期", "席位计费开户、私有化交付包、审计合规"),
]
ny = 3.15
for k, v in nexts:
    add_textbox(s, Inches(1.1), Inches(ny), Inches(1.5), Inches(0.4), k, size=14, bold=True, color=C_ACCENT)
    add_textbox(s, Inches(2.8), Inches(ny), Inches(9.2), Inches(0.4), v, size=14, color=C_LIGHT)
    ny += 0.55

add_textbox(
    s,
    Inches(0.7),
    Inches(5.3),
    Inches(11.9),
    Inches(1.4),
    "收尾句：壁垒不是功能清单，而是 租户权限 + RAG 可引用 + 真实自动发版 绑在一起。\n"
    "目前主链路已打通；下一步让助手在权限内真正办事。\n\n"
    "汇报完毕，请老师批评指正。",
    size=15,
    color=C_LIGHT,
)
add_footer(s, 8)

# ---------- save ----------
base = Path(r"D:\专高五前两个月\项目\专高六第一周个人项目\docs")
v2 = base / "智企协同-答辩PPT-五点结构-v2.pptx"
primary = base / "智企协同-答辩PPT-五点结构.pptx"
fallback = base / "智企协同-答辩PPT-五点结构-含AI指标.pptx"
tmp = base / "_ppt_tmp_build.pptx"

prs.save(str(tmp))


def try_copy(src: Path, dst: Path) -> bool:
    try:
        shutil.copyfile(src, dst)
        print("OK", dst)
        return True
    except PermissionError:
        print("LOCKED", dst)
        return False


ok_v2 = try_copy(tmp, v2)
ok_primary = try_copy(tmp, primary)
if not ok_v2 and not ok_primary:
    shutil.copyfile(tmp, fallback)
    print("OK", fallback)

tmp.unlink(missing_ok=True)
