# -*- coding: utf-8 -*-
"""平台内容画像（同源不同形的适配依据）。

数据来自公开的平台运营常识 + 2025/26 多平台运营调研，非硬编码 selector，
页面改版不影响本模块。每个平台定义：标题长度、话题数量、文风、正文结构、
标签习惯、是否适合emoji、开头钩子模板。

原则：tool 做适配，人做分身。这里只做"形式适配"，观点与事实保持原稿不变。
"""
from __future__ import annotations

PLATFORMS = {
    "xiaohongshu": {
        "label": "小红书",
        "title_max": 20,
        "body_max": 1000,
        "topics": 6,
        "style": "口语化、第一人称、亲测分享",
        "structure": "痛点开头 → 个人体验 → 干货分点 → 互动结尾",
        "emoji": True,
        "tag_prefix": "#",
        "hook": ["谁懂啊！", "姐妹们，", "踩过坑才懂：", "亲测有效，"],
        "title_hint": "emoji + 数字 + 结果导向，制造点击欲",
    },
    "douyin": {
        "label": "抖音",
        "title_max": 30,
        "body_max": 1000,
        "topics": 5,
        "style": "短句、强钩子、口语",
        "structure": "前3秒钩子 → 冲突/反转 → 干货 → 引导互动",
        "emoji": True,
        "tag_prefix": "#",
        "hook": ["3秒告诉你", "别再被坑了！", "90%的人不知道", "真相是："],
        "title_hint": "悬念+利益点，句子短，结尾留钩子",
    },
    "wechat": {
        "label": "微信公众号",
        "title_max": 30,
        "body_max": 5000,
        "topics": 0,
        "style": "专业、深度、可长文",
        "structure": "引子 → 背景 → 方法/案例 → 结论 → 引导关注",
        "emoji": False,
        "tag_prefix": "",
        "hook": ["这篇文章，", "我们先从一件事说起：", "很多人问过我："],
        "title_hint": "信息量足、可带数字、突出价值，不标题党",
    },
    "zhihu": {
        "label": "知乎",
        "title_max": 40,
        "body_max": 6000,
        "topics": 3,
        "style": "理性、专业、有据、去营销腔",
        "structure": "先给结论 → 分点论证 → 数据/经验支撑 → 补充",
        "emoji": False,
        "tag_prefix": "",
        "hook": ["先说结论：", "这个问题要分情况：", "从我的经验看，" ],
        "title_hint": "问题式/结论式，专业克制，少情绪",
    },
    "baijiahao": {
        "label": "百家号",
        "title_max": 30,
        "body_max": 3000,
        "topics": 3,
        "style": "资讯、干货、搜索友好",
        "structure": "标题带关键词 → 导语 → 分段干货 → 总结",
        "emoji": False,
        "tag_prefix": "",
        "hook": ["近日，", "据了解，", "随着…的发展，"],
        "title_hint": "前置核心搜索关键词，利于长尾收录",
    },
    "weibo": {
        "label": "微博",
        "title_max": 40,
        "body_max": 2000,
        "topics": 4,
        "style": "简短、有观点、易转发",
        "structure": "一句话观点 → 补充 → 话题标签",
        "emoji": True,
        "tag_prefix": "#",
        "hook": ["说个事实：", "转发这条：", "今天想到一句话："],
        "title_hint": "短平快，金句化，带话题",
    },
    "bilibili": {
        "label": "B站",
        "title_max": 40,
        "body_max": 2000,
        "topics": 4,
        "style": "年轻化、有趣、UP主口吻",
        "structure": "开场 → 正片 → 彩蛋 → 三连引导",
        "emoji": True,
        "tag_prefix": "#",
        "hook": ["大家好，我是", "这期我们聊聊", "前方干货预警："],
        "title_hint": "带悬念/反差，可用括号补充，吸引点进来",
    },
    "video_channel": {
        "label": "视频号",
        "title_max": 30,
        "body_max": 1000,
        "topics": 4,
        "style": "熟人社交、真诚、价值感",
        "structure": "问候 → 价值点 → 案例 → 引导转发",
        "emoji": True,
        "tag_prefix": "#",
        "hook": ["分享一个", "最近发现", "推荐给需要的朋友："],
        "title_hint": "真诚、有价值感，适合熟人转发语境",
    },
}


def list_platforms() -> list[dict]:
    return [
        {"key": k, "label": v["label"], "title_max": v["title_max"],
         "topics": v["topics"], "style": v["style"]}
        for k, v in PLATFORMS.items()
    ]


def get_profile(key: str) -> dict | None:
    key = (key or "").strip().lower()
    if key in PLATFORMS:
        return PLATFORMS[key]
    # 中文名兼容
    for k, v in PLATFORMS.items():
        if v["label"] == key:
            return v
    return None
