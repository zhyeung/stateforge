"""微信商城 L1 风险卡片（硬编码示例数据）

为 Sprint 2 提供预置的 L1 元数据卡片，用于 RAG 检索演示。
覆盖微信小程序商城开发中的常见风险和规范要求。
"""

from stateforge.rag.models import RAGCard


def build_demo_l1_cards() -> list[RAGCard]:
    """构建演示用 L1 风险卡片集合

    覆盖微信商城开发中需要确认的关键风险点。

    Returns:
        list[RAGCard]: L1 卡片列表
    """
    return [
        RAGCard(
            id="risk_wx_pay_license",
            domain="wechat-miniapp",
            type="risk",
            level="L1",
            trigger=["支付", "收款", "微信支付", "pay", "payment"],
            condition="微信小程序涉及支付功能",
            summary="微信支付需企业资质，个人主体不可用。需完成商户号注册和 API 密钥配置。",
            question_to_ask="您的公司是否已具备企业资质？是否有已注册的微信支付商户号？",
            risk_level="critical",
            source="微信支付官方文档 v2024",
            region=["cn"],
            related_risks=["risk_refund_logic"],
        ),
        RAGCard(
            id="risk_wx_live_plugin",
            domain="wechat-miniapp",
            type="compliance",
            level="L1",
            trigger=["直播", "视频", "live", "video"],
            condition="小程序需要使用直播功能",
            summary="微信直播插件需企业主体 + 特定类目资质，费用 ¥2000-5000/月。",
            question_to_ask="您的项目是否需要直播功能？是否了解相关资质要求？",
            risk_level="high",
            source="微信开放社区",
            region=["cn"],
        ),
        RAGCard(
            id="risk_privacy",
            domain="wechat-miniapp",
            type="compliance",
            level="L1",
            trigger=["用户信息", "手机号", "地址", "隐私", "privacy", "个人信息"],
            condition="小程序收集用户个人信息",
            summary="收集用户信息需提供隐私协议，并在首次使用时弹窗授权。违规可能被下架。",
            question_to_ask="您的应用是否需要收集用户手机号、地址等个人信息？是否已准备隐私协议？",
            risk_level="critical",
            source="微信小程序平台运营规范",
            region=["cn"],
        ),
        RAGCard(
            id="risk_font_copyright",
            domain="design",
            type="risk",
            level="L1",
            trigger=["字体", "设计", "样式", "UI", "font", "design"],
            condition="项目包含视觉设计",
            summary="商用字体需正版授权（如方正、汉仪），侵权赔偿 100 万起。建议使用开源字体。",
            question_to_ask="您的项目设计稿中使用的字体是否有正版授权？",
            risk_level="medium",
            source="字体版权相关法规",
            region=["cn"],
        ),
        RAGCard(
            id="risk_refund_logic",
            domain="wechat-miniapp",
            type="risk",
            level="L1",
            trigger=["退款", "退货", "refund", "return"],
            condition="涉及退款/退货业务逻辑",
            summary="退款逻辑复杂度高：需考虑原路退回、到账时间、退款状态同步。",
            question_to_ask="退款是否支持部分退款？退款到账时间预期多久？",
            risk_level="medium",
            source="电商平台最佳实践",
            region=["cn"],
            related_risks=["risk_wx_pay_license"],
        ),
        RAGCard(
            id="risk_cross_border",
            domain="software",
            type="compliance",
            level="L1",
            trigger=["海外", "跨境", "国外", "international"],
            condition="项目目标用户包含海外市场",
            summary="跨境服务需遵守目标地区数据保护法规（如 GDPR、CCPA）。",
            question_to_ask="项目是否面向海外用户？是否需要多语言和多币种支持？",
            risk_level="high",
            source="GDPR / CCPA 法规",
            region=["eu", "us"],
        ),
        RAGCard(
            id="risk_gdpr",
            domain="software",
            type="compliance",
            level="L1",
            trigger=["欧盟", "欧洲", "欧洲用户", "GDPR", "gdpr"],
            condition="项目服务欧洲用户",
            summary="GDPR 要求数据可删除、可导出、需明确同意。违规罚款最高 2000 万欧元或 4% 年营收。",
            question_to_ask="项目是否服务欧洲用户？是否已规划数据删除和导出功能？",
            risk_level="critical",
            source="GDPR 法规",
            region=["eu"],
        ),
        RAGCard(
            id="cost_wechat_cloud",
            domain="wechat-miniapp",
            type="cost",
            level="L1",
            trigger=["服务器", "部署", "云服务", "server", "cloud"],
            condition="小程序需要后端服务",
            summary="微信云开发基础版 ¥0/月（有调用限制），标准版 ¥99-299/月。自建服务器需 HTTPS 证书。",
            question_to_ask="您倾向于使用微信云开发还是自建后端服务？",
            risk_level="low",
            source="微信云开发官方定价",
            region=["cn"],
        ),
    ]
