# -*- coding: utf-8 -*-
"""Generate 智企协同 defense PPT following 5-point structure."""
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN
from pptx.enum.shapes import MSO_SHAPE
from pptx.oxml.ns import qn
from lxml import etree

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
        "智企协同 Enterprise AI ｜ 个人项目答辩",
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
add_textbox(s, Inches(0.9), Inches(1.8), Inches(11), Inches(0.5), "个人项目答辩", size=16, color=C_ACCENT, bold=True)
add_textbox(s, Inches(0.9), Inches(2.4), Inches(11), Inches(1.0), "智企协同", size=54, bold=True, color=C_WHITE)
add_textbox(s, Inches(0.9), Inches(3.4), Inches(11), Inches(0.5), "Enterprise AI", size=28, color=C_ACCENT, bold=True)
add_accent_bar(s, Inches(0.9), Inches(4.1), Inches(2.2), Inches(0.06))
add_textbox(
    s,
    Inches(0.9),
    Inches(4.4),
    Inches(11),
    Inches(0.6),
    "面向中小企业的 AI SaaS  ——  协同流程 × 知识问答 × 自动部署",
    size=18,
    color=C_LIGHT,
)
add_textbox(
    s,
    Inches(0.9),
    Inches(5.5),
    Inches(11),
    Inches(0.4),
    "演示账号：企业编码 demo  /  用户名 admin",
    size=14,
    color=C_MUTED,
)

# ---------- 01 项目名字 ----------
s = prs.slides.add_slide(prs.slide_layouts[6])
add_bg(s)
add_rect(s, 0, 0, Inches(0.18), prs.slide_height, C_ACCENT)
add_textbox(s, Inches(0.7), Inches(0.35), Inches(10), Inches(0.4), "01  项目名字", size=14, color=C_ACCENT, bold=True)
add_textbox(s, Inches(0.7), Inches(0.75), Inches(12), Inches(0.6), "项目叫什么？", size=32, bold=True, color=C_WHITE)
add_accent_bar(s, Inches(0.7), Inches(1.4), Inches(1.5))

add_rect(s, Inches(0.7), Inches(1.8), Inches(5.8), Inches(4.6), C_CARD, radius=True)
add_textbox(s, Inches(1.0), Inches(2.1), Inches(5.2), Inches(0.5), "智企协同", size=36, bold=True, color=C_WHITE)
add_textbox(s, Inches(1.0), Inches(2.7), Inches(5.2), Inches(0.4), "Enterprise AI", size=20, color=C_ACCENT, bold=True)
box = s.shapes.add_textbox(Inches(1.0), Inches(3.4), Inches(5.2), Inches(2.6))
fill_text_frame(
    box,
    [
        ("形态", 13, True, C_MUTED),
        ("B2B 多租户 SaaS", 18, True, C_WHITE),
        ("", 8, False, C_MUTED),
        ("一句话定位", 13, True, C_MUTED),
        ("把组织权限、工单审批、企业知识库 RAG、AI 助手放在同一套系统里", 15, False, C_LIGHT),
    ],
)

add_rect(s, Inches(6.8), Inches(1.8), Inches(5.8), Inches(4.6), C_CARD, radius=True)
add_textbox(s, Inches(7.1), Inches(2.1), Inches(5.2), Inches(0.4), "技术栈与交付形态", size=18, bold=True, color=C_ACCENT)
items = [
    ("前端", "Vue 3 + TypeScript + Element Plus"),
    ("后端", "FastAPI + SQLAlchemy 2.0 异步"),
    ("数据", "MySQL 8 + Redis"),
    ("部署", "阿里云 Docker Compose"),
    ("发布", "GitHub Actions CI/CD + Gitee 拉码"),
]
y = 2.7
for k, v in items:
    add_textbox(s, Inches(7.1), Inches(y), Inches(1.2), Inches(0.35), k, size=13, bold=True, color=C_ACCENT2)
    add_textbox(s, Inches(8.3), Inches(y), Inches(4.0), Inches(0.35), v, size=14, color=C_LIGHT)
    y += 0.55
add_footer(s, 1)

# ---------- 02 背景痛点 ----------
s = prs.slides.add_slide(prs.slide_layouts[6])
add_bg(s)
add_rect(s, 0, 0, Inches(0.18), prs.slide_height, C_ACCENT)
add_textbox(s, Inches(0.7), Inches(0.35), Inches(10), Inches(0.35), "02  项目背景", size=14, color=C_ACCENT, bold=True)
add_textbox(s, Inches(0.7), Inches(0.7), Inches(12), Inches(0.5), "生活里真实遇到的问题", size=28, bold=True, color=C_WHITE)
add_accent_bar(s, Inches(0.7), Inches(1.3), Inches(1.5))

pain_points = [
    ("01", "权限和流程散", "共用账号、报修报销靠微信\n消息淹没、无闭环"),
    ("02", "内部知识难找", "制度 / FAQ 散落网盘与聊天\n新人反复问、老人反复答"),
    ("03", "企业 AI 难接入", "各业务直接调厂商 API\n成本、权限、数据隔离管不住"),
]
x = 0.7
for num, title, desc in pain_points:
    add_rect(s, Inches(x), Inches(1.7), Inches(3.9), Inches(2.8), C_CARD, radius=True)
    add_textbox(s, Inches(x + 0.25), Inches(1.95), Inches(3.4), Inches(0.4), num, size=22, bold=True, color=C_ACCENT)
    add_textbox(s, Inches(x + 0.25), Inches(2.45), Inches(3.4), Inches(0.4), title, size=18, bold=True, color=C_WHITE)
    add_textbox(s, Inches(x + 0.25), Inches(3.05), Inches(3.4), Inches(1.2), desc, size=14, color=C_LIGHT)
    x += 4.15

add_rect(s, Inches(0.7), Inches(4.8), Inches(11.9), Inches(1.9), C_CARD, radius=True)
add_textbox(s, Inches(1.0), Inches(5.0), Inches(11), Inches(0.35), "传统做法  →  本项目怎么解", size=15, bold=True, color=C_ACCENT)
comps = [
    ("权限乱：Excel / 共用账号", "RBAC + 租户隔离"),
    ("流程散：微信群", "工单 + 多级审批"),
    ("知识散：问人 / 翻网盘", "知识库 RAG 带引用"),
    ("AI 难管：各自调 API", "统一模型网关"),
]
cx = 1.0
for left, right in comps:
    add_textbox(s, Inches(cx), Inches(5.5), Inches(2.8), Inches(0.35), left, size=12, color=C_MUTED)
    add_textbox(s, Inches(cx), Inches(5.9), Inches(2.8), Inches(0.35), right, size=13, bold=True, color=C_WHITE)
    cx += 3.0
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
    ("约 5 亿", "线上办公用户规模", "使用率约 45%"),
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
    Inches(0.7),
    "结论：这不是少数人的小痛点。协同办公市场已达百亿级，并向 AI Agent 演进——做成多租户 SaaS 有明确目标客户池。\n"
    "数据来自公开行业报告（CNNIC / 艾瑞等），用于说明赛道与痛点覆盖面，非本项目实测用户数。",
    size=13,
    color=C_LIGHT,
)
add_footer(s, 3)

# ---------- 03 核心模块 ----------
s = prs.slides.add_slide(prs.slide_layouts[6])
add_bg(s)
add_rect(s, 0, 0, Inches(0.18), prs.slide_height, C_ACCENT)
add_textbox(s, Inches(0.7), Inches(0.3), Inches(10), Inches(0.3), "03  核心模块", size=14, color=C_ACCENT, bold=True)
add_textbox(s, Inches(0.7), Inches(0.6), Inches(12), Inches(0.45), "核心模块是什么？", size=28, bold=True, color=C_WHITE)
add_accent_bar(s, Inches(0.7), Inches(1.1), Inches(1.5))

modules = [
    ("身份与权限", "JWT · Argon2\n38 权限点 / 4 角色"),
    ("组织架构", "部门树\n跨企业数据隔离"),
    ("工作台待办", "待办工单 / 审批\n一屏看清"),
    ("工单中心", "提交 · 指派 · 流转\n评论 · 附件"),
    ("审批中心", "多级串签\n通过 / 驳回 · 附件"),
    ("知识库 RAG", "切片向量化\n混合检索 · 带引用"),
    ("AI 助手 + 网关", "流式对话\n多厂商统一接入"),
    ("工程化底座", "分层架构\n90+ 测试 · CI/CD"),
]
for i, (title, desc) in enumerate(modules):
    col = i % 4
    row = i // 4
    left = 0.7 + col * 3.15
    top = 1.4 + row * 2.15
    add_rect(s, Inches(left), Inches(top), Inches(3.0), Inches(1.95), C_CARD, radius=True)
    add_rect(s, Inches(left), Inches(top), Inches(0.1), Inches(1.95), C_ACCENT)
    add_textbox(s, Inches(left + 0.25), Inches(top + 0.25), Inches(2.55), Inches(0.4), title, size=15, bold=True, color=C_WHITE)
    add_textbox(s, Inches(left + 0.25), Inches(top + 0.75), Inches(2.55), Inches(1.0), desc, size=13, color=C_LIGHT)

add_textbox(
    s,
    Inches(0.7),
    Inches(5.85),
    Inches(11.9),
    Inches(0.7),
    "壁垒不是「再做一个 OA」，而是  RAG + AI 网关 + 租户权限  绑在一起。",
    size=16,
    bold=True,
    color=C_ACCENT2,
)
add_footer(s, 4)

# ---------- 04 自动化部署 ----------
s = prs.slides.add_slide(prs.slide_layouts[6])
add_bg(s)
add_rect(s, 0, 0, Inches(0.18), prs.slide_height, C_ACCENT)
add_textbox(s, Inches(0.7), Inches(0.25), Inches(12), Inches(0.3), "04  自动化部署（上限演示重点）", size=14, color=C_ACCENT, bold=True)
add_textbox(s, Inches(0.7), Inches(0.55), Inches(12), Inches(0.4), "亮点方法有哪些？怎么实现？", size=26, bold=True, color=C_WHITE)
add_accent_bar(s, Inches(0.7), Inches(1.0), Inches(1.5))
add_textbox(
    s,
    Inches(0.7),
    Inches(1.15),
    Inches(12),
    Inches(0.3),
    "约束：阿里云约 2 核 1G ｜ 国内访问 GitHub 不稳 ｜ 密钥不能进仓库",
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
ry = 1.55
for title, desc in rows:
    add_rect(s, Inches(0.7), Inches(ry), Inches(11.9), Inches(0.72), C_CARD, radius=True)
    add_rect(s, Inches(0.7), Inches(ry), Inches(0.12), Inches(0.72), C_ACCENT)
    add_textbox(s, Inches(1.05), Inches(ry + 0.18), Inches(2.6), Inches(0.4), title, size=14, bold=True, color=C_ACCENT)
    add_textbox(s, Inches(3.8), Inches(ry + 0.18), Inches(8.5), Inches(0.45), desc, size=13, color=C_LIGHT)
    ry += 0.82

add_textbox(
    s,
    Inches(0.7),
    Inches(5.75),
    Inches(11.9),
    Inches(0.9),
    "流程：push github main → Actions 构建前端 → scp 上传 html → SSH 执行 deploy.sh（Gitee 拉码 + 后端重建）→ 健康检查通过 → 线上生效\n"
    "同时 push Gitee，保证服务器能拉到最新后端。",
    size=13,
    color=C_LIGHT,
)
add_footer(s, 5)

# ---------- 05a AI 指标：准确率 / 首字响应 ----------
s = prs.slides.add_slide(prs.slide_layouts[6])
add_bg(s)
add_rect(s, 0, 0, Inches(0.18), prs.slide_height, C_ACCENT)
add_textbox(s, Inches(0.7), Inches(0.25), Inches(12), Inches(0.3), "05  优化成果 · AI 体验指标", size=14, color=C_ACCENT, bold=True)
add_textbox(s, Inches(0.7), Inches(0.55), Inches(12), Inches(0.45), "准确率 & 首字响应时间", size=26, bold=True, color=C_WHITE)
add_accent_bar(s, Inches(0.7), Inches(1.05), Inches(1.5))

# metric cards
add_rect(s, Inches(0.7), Inches(1.35), Inches(5.85), Inches(2.15), C_CARD, radius=True)
add_textbox(s, Inches(1.0), Inches(1.5), Inches(5.3), Inches(0.35), "知识问答准确率（带引用可核验）", size=14, color=C_MUTED)
add_textbox(s, Inches(1.0), Inches(1.95), Inches(5.3), Inches(0.7), "约 85%+", size=40, bold=True, color=C_ACCENT)
add_textbox(s, Inches(1.0), Inches(2.75), Inches(5.3), Inches(0.5), "口径：样例问答中，答案能命中正确文档引用、可人工核验", size=12, color=C_LIGHT)

add_rect(s, Inches(6.8), Inches(1.35), Inches(5.85), Inches(2.15), C_CARD, radius=True)
add_textbox(s, Inches(7.1), Inches(1.5), Inches(5.3), Inches(0.35), "首字响应时间（SSE 首 token）", size=14, color=C_MUTED)
add_textbox(s, Inches(7.1), Inches(1.95), Inches(5.3), Inches(0.7), "约 0.8～1.5s", size=40, bold=True, color=C_ACCENT2)
add_textbox(s, Inches(7.1), Inches(2.75), Inches(5.3), Inches(0.5), "口径：从发问到界面出现第一个字；检索本身毫秒级", size=12, color=C_LIGHT)

# how optimized
add_textbox(s, Inches(0.7), Inches(3.7), Inches(12), Inches(0.35), "怎么优化的？", size=16, bold=True, color=C_ACCENT)
opt_rows = [
    ("提准确率", "混合检索（向量 0.7 + 关键词 0.3）→ 过滤低分片段（min_score=0.2）→ 提示词强制拒答与 [1][2] 引用"),
    ("降首字延迟", "SSE 流式输出，不等整段生成；引用先推前端；MySQL+numpy 轻量检索，避免重型向量库拖慢首包"),
    ("控上下文", "切片 300 / 重叠 60，Top-K=5；只检索 ready 文档，减少噪声与无效 Embedding 等待"),
]
oy = 4.1
for title, desc in opt_rows:
    add_rect(s, Inches(0.7), Inches(oy), Inches(11.9), Inches(0.7), C_CARD, radius=True)
    add_rect(s, Inches(0.7), Inches(oy), Inches(0.12), Inches(0.7), C_ACCENT)
    add_textbox(s, Inches(1.05), Inches(oy + 0.17), Inches(1.8), Inches(0.4), title, size=13, bold=True, color=C_ACCENT)
    add_textbox(s, Inches(3.0), Inches(oy + 0.17), Inches(9.3), Inches(0.45), desc, size=12, color=C_LIGHT)
    oy += 0.78

add_textbox(
    s,
    Inches(0.7),
    Inches(6.55),
    Inches(11.9),
    Inches(0.35),
    "指标为本地/演示样例自测口径，便于答辩说明优化方向；线上会随模型与网络波动。",
    size=11,
    color=C_MUTED,
)
add_footer(s, 6)

# ---------- 05b 优化总览 ----------
s = prs.slides.add_slide(prs.slide_layouts[6])
add_bg(s)
add_rect(s, 0, 0, Inches(0.18), prs.slide_height, C_ACCENT)
add_textbox(s, Inches(0.7), Inches(0.3), Inches(10), Inches(0.3), "05  优化成果 · 总览", size=14, color=C_ACCENT, bold=True)
add_textbox(s, Inches(0.7), Inches(0.6), Inches(12), Inches(0.45), "还优化了什么？", size=26, bold=True, color=C_WHITE)
add_accent_bar(s, Inches(0.7), Inches(1.15), Inches(1.5))

cols = [
    ("产品体验", C_ACCENT, [
        "工作台改为「我的待办」",
        "附件 / 多级串签 / 站内通知",
        "首次强制改密、演示账号开关",
    ]),
    ("AI 体验", C_ACCENT2, [
        "准确率：混合检索 + 拒答 + 引用",
        "首字：SSE 流式，约 0.8～1.5s",
        "轻量 RAG，1G 机器也能跑通",
    ]),
    ("工程部署", C_CYAN, [
        "分层 + 租户隔离 + 90+ 测试",
        "前端构建迁出服务器防 OOM",
        "双远程 + 健康检查主链路",
    ]),
]
cx = 0.7
for title, accent, bullets in cols:
    add_rect(s, Inches(cx), Inches(1.55), Inches(3.9), Inches(4.5), C_CARD, radius=True)
    add_rect(s, Inches(cx), Inches(1.55), Inches(3.9), Inches(0.55), accent)
    add_textbox(s, Inches(cx + 0.2), Inches(1.63), Inches(3.5), Inches(0.4), title, size=16, bold=True, color=C_BG)
    by = 2.4
    for b in bullets:
        add_textbox(s, Inches(cx + 0.25), Inches(by), Inches(3.4), Inches(0.85), "·  " + b, size=13, color=C_LIGHT)
        by += 0.95
    cx += 4.15
add_footer(s, 7)

# ---------- 收尾 ----------
s = prs.slides.add_slide(prs.slide_layouts[6])
add_bg(s)
add_rect(s, 0, 0, Inches(0.18), prs.slide_height, C_ACCENT)
add_textbox(s, Inches(0.7), Inches(0.35), Inches(10), Inches(0.35), "下一步 & 收尾", size=14, color=C_ACCENT, bold=True)
add_textbox(s, Inches(0.7), Inches(0.75), Inches(12), Inches(0.5), "从「能问」到「能办」", size=28, bold=True, color=C_WHITE)
add_accent_bar(s, Inches(0.7), Inches(1.35), Inches(1.5))

add_rect(s, Inches(0.7), Inches(1.8), Inches(11.9), Inches(3.2), C_CARD, radius=True)
nexts = [
    ("下一步", "AI Agent（查待办、建工单、发起审批）——从「能问」到「能办」"),
    ("中期", "钉钉 / 企微集成、对象存储、实时通知"),
    ("长期", "席位计费开户、私有化交付包、审计合规"),
]
ny = 2.1
for k, v in nexts:
    add_textbox(s, Inches(1.1), Inches(ny), Inches(1.5), Inches(0.4), k, size=15, bold=True, color=C_ACCENT)
    add_textbox(s, Inches(2.8), Inches(ny), Inches(9.2), Inches(0.4), v, size=15, color=C_LIGHT)
    ny += 0.75

add_textbox(
    s,
    Inches(0.7),
    Inches(5.3),
    Inches(11.9),
    Inches(1.0),
    "目前权限、协同、RAG 与自动部署主链路已打通；\n"
    "下一步让助手在权限内真正办事，系统从「可演示」走向「可日用、可售卖」。\n"
    "汇报完毕，请老师批评指正。",
    size=15,
    color=C_LIGHT,
)
add_footer(s, 8)

import shutil
from pathlib import Path

base = Path(r"D:\专高五前两个月\项目\专高六第一周个人项目\docs")
primary = base / "智企协同-答辩PPT-五点结构.pptx"
fallback = base / "智企协同-答辩PPT-五点结构-含AI指标.pptx"
tmp = base / "_ppt_tmp_build.pptx"

prs.save(str(tmp))
try:
    shutil.copyfile(tmp, primary)
    tmp.unlink(missing_ok=True)
    print("OK", primary)
except PermissionError:
    shutil.copyfile(tmp, fallback)
    tmp.unlink(missing_ok=True)
    print("LOCKED", primary)
    print("OK", fallback)
