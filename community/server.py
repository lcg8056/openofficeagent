"""
Open Office Agent 内置开源社区
开源组装：FlaskBB 2.x（版块/主题/回复/用户认证/权限/搜索/管理后台）
内嵌方式：社区服务跑在本机 127.0.0.1:8767，
主窗口「🌐 社区」按钮直接用浏览器引擎打开新标签页加载，无需跳转外部。

启动：python -m community.server --port 8767
首次启动自动建库 + 创建默认分类/版块/管理员（admin，密码随机生成见数据目录 admin_password.txt）
数据目录：~/.openofficeagent/community/
"""

import os
import sys
import copy
import argparse

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)

INSTANCE = os.path.join(os.path.expanduser("~/.openofficeagent"), "community")
os.makedirs(os.path.join(INSTANCE, "logs"), exist_ok=True)


def build_config(instance: str):
    """构造 FlaskBB 配置类：数据/搜索索引放入 instance 目录
    （日志由 FlaskBB 默认配置管理，仅需确保包上级 logs 目录存在）"""

    class CommunityConfig:
        SQLALCHEMY_DATABASE_URI = f"sqlite:///{os.path.join(instance, 'flaskbb.db')}"
        WHOOSHEE_DIR = os.path.join(instance, "whoosh")
        SECRET_KEY = os.environ.get("COMMUNITY_SECRET", "openofficeagent-community-secret")
        USE_DEFAULT_LOGGING = True
        DEBUG = False

    return CommunityConfig


def create_community_app(instance: str = INSTANCE):
    """创建并初始化 FlaskBB 应用"""
    # FlaskBB 在配置合并前就初始化日志（默认指向包上级的 logs 目录），先确保目录存在
    import flaskbb as _fb

    os.makedirs(
        os.path.join(os.path.dirname(os.path.dirname(_fb.__file__)), "logs"),
        exist_ok=True,
    )

    from flaskbb import create_app

    app = create_app(config=build_config(instance), instance_path=instance)
    with app.app_context():
        _init_data()
    return app


def _init_data():
    """初始化数据库与默认数据（组/设置/管理员/分类/版块）"""
    from flaskbb.extensions import db
    from flaskbb.forum.models import Category, Forum
    from flaskbb.user.models import User
    from flaskbb.utils.populate import (
        create_default_groups,
        create_default_settings,
        create_user,
        create_welcome_forum,
    )

    db.create_all()

    # 默认组 + 默认设置（guest/member/moderator/admin 等）
    if not User.query.filter_by(username="admin").first():
        create_default_groups()
        create_default_settings()
        # 管理员密码：环境变量 COMMUNITY_ADMIN_PASSWORD 可覆盖；否则随机生成并落盘
        admin_pw = os.environ.get("COMMUNITY_ADMIN_PASSWORD") or _community_admin_password()
        create_user("admin", admin_pw, "admin@openofficeagent.local", "admin")
        create_welcome_forum()
        db.session.commit()

    # 默认分类与版块（按标题幂等创建；save() 自动关联可见组）
    if not Category.query.filter_by(title="公告").first():
        cat_announce = Category(title="公告", description="官方公告、更新日志与使用指南")
        cat_announce.save()
        cat_community = Category(title="社区交流", description="功能讨论、插件分享、互助问答")
        cat_community.save()

        Forum(title="官方公告", description="Open Office Agent 官方发布与更新",
              category_id=cat_announce.id, position=1).save()
        Forum(title="功能讨论", description="讨论新功能与使用技巧",
              category_id=cat_community.id, position=1).save()
        Forum(title="插件分享", description="分享你开发或发现的好插件",
              category_id=cat_community.id, position=2).save()
        Forum(title="问题求助", description="遇到问题来这里提问",
              category_id=cat_community.id, position=3).save()


def _community_admin_password() -> str:
    """随机生成社区管理员密码并持久化（安全收敛，避免硬编码 admin123）"""
    import secrets

    pw_file = os.path.join(INSTANCE, "admin_password.txt")
    if os.path.exists(pw_file):
        with open(pw_file, "r", encoding="utf-8") as f:
            return f.read().strip()
    pw = secrets.token_urlsafe(12)
    try:
        with open(pw_file, "w", encoding="utf-8") as f:
            f.write(pw)
        print(f"⚠️  已生成随机社区管理员密码，保存在 {pw_file}")
    except Exception:
        pass
    return pw


def main():
    parser = argparse.ArgumentParser(description="Open Office Agent 内置开源社区")
    parser.add_argument("--host", default="127.0.0.1", help="监听地址（默认 127.0.0.1）")
    parser.add_argument("--port", type=int, default=8767, help="监听端口（默认 8767）")
    args = parser.parse_args()

    app = create_community_app()
    print(f"社区服务已启动: http://{args.host}:{args.port}  （管理员密码见 {INSTANCE}/admin_password.txt 或环境变量 COMMUNITY_ADMIN_PASSWORD）")
    app.run(host=args.host, port=args.port, debug=False)


if __name__ == "__main__":
    main()
