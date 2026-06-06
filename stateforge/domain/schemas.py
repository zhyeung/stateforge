"""领域定义 Schema

定义平台支持的领域结构和领域扩展机制。
每个领域包含 State 树骨架、特有风险卡片和交付物模板。
"""

from pydantic import BaseModel, ConfigDict, Field


class DomainDefinition(BaseModel):
    """领域定义

    描述一个项目领域（如"微信小程序"、"餐饮海报设计"）的完整结构，
    包括典型的 State 树骨架、风险卡片、交付物模板和所需资质。

    Attributes:
        domain_id: 领域唯一标识（如 "software/wechat-miniapp"）
        name: 领域名称
        parent_domain: 父领域 ID
        state_tree_skeleton: 典型 State 树结构（JSON 格式）
        l1_cards: 领域特有 L1 风险卡片
        l2_paradigms: L2 推荐方案列表
        deliverable_template: 交付物模板路径
        required_certifications: 需要的资质列表
        description: 领域描述
    """

    domain_id: str
    name: str
    parent_domain: str = ""
    state_tree_skeleton: dict = Field(default_factory=dict)
    l1_cards: list[dict] = Field(default_factory=list)
    l2_paradigms: list[dict] = Field(default_factory=list)
    deliverable_template: str = "software_spec"
    required_certifications: list[str] = Field(default_factory=list)
    description: str = ""

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "domain_id": "software/wechat-miniapp",
                "name": "微信小程序",
                "parent_domain": "software",
                "state_tree_skeleton": {
                    "root": {
                        "name": "微信小程序项目",
                        "children": [
                            {"name": "用户系统", "level": "L1"},
                            {"name": "支付系统", "level": "L1"},
                        ]
                    }
                },
                "required_certifications": ["企业营业执照", "微信支付商户号"],
            }
        }
    )


# ========== 预置领域 ==========

SOFTWARE_WEAPP_DOMAIN = DomainDefinition(
    domain_id="software/wechat-miniapp",
    name="微信小程序",
    parent_domain="software",
    description="微信小程序商城类项目，包含用户系统、商品管理、支付系统等核心模块。",
    state_tree_skeleton={
        "root": {
            "name": "微信小程序项目",
            "level": "L1",
            "children": [
                {
                    "name": "用户系统", "level": "L1",
                    "children": [
                        {"name": "手机号登录", "level": "L2"},
                        {"name": "微信授权登录", "level": "L2"},
                    ],
                },
                {
                    "name": "商品管理", "level": "L1",
                    "children": [
                        {"name": "商品列表", "level": "L2"},
                        {"name": "商品详情", "level": "L2"},
                        {"name": "分类筛选", "level": "L3"},
                    ],
                },
                {
                    "name": "支付系统", "level": "L1",
                    "children": [
                        {"name": "微信支付", "level": "L2"},
                        {"name": "退款逻辑", "level": "L2"},
                    ],
                },
            ],
        }
    },
    required_certifications=["企业营业执照", "微信支付商户号"],
)

DESIGN_POSTER_FOOD_DOMAIN = DomainDefinition(
    domain_id="design/poster/food",
    name="餐饮海报设计",
    parent_domain="design/poster",
    description="餐饮食材海报设计项目，包含风格确认、尺寸规格、文案设计等环节。",
    state_tree_skeleton={
        "root": {
            "name": "餐饮海报设计项目",
            "level": "L1",
            "children": [
                {
                    "name": "风格确认", "level": "L1",
                    "children": [
                        {"name": "国潮风格", "level": "L2"},
                        {"name": "极简风格", "level": "L2"},
                        {"name": "日式风格", "level": "L2"},
                    ],
                },
                {
                    "name": "尺寸规格", "level": "L1",
                    "children": [
                        {"name": "A3 竖版", "level": "L2"},
                        {"name": "A4 横版", "level": "L2"},
                        {"name": "方形 1:1", "level": "L2"},
                    ],
                },
                {
                    "name": "文案设计", "level": "L1",
                    "children": [
                        {"name": "主标题文案", "level": "L2"},
                        {"name": "价格标签", "level": "L2"},
                        {"name": "食材描述", "level": "L2"},
                    ],
                },
                {
                    "name": "字体选择", "level": "L1",
                    "children": [
                        {"name": "商用字体授权", "level": "L2"},
                        {"name": "开源字体", "level": "L2"},
                    ],
                },
            ],
        }
    },
    required_certifications=["食品经营许可证（如涉及）"],
    l1_cards=[
        {
            "id": "risk_food_image_copyright",
            "trigger": ["图片", "素材", "照片"],
            "condition": "使用美食摄影图片",
            "summary": "商业用途的美食图片需正版授权，侵权赔偿 5 万起。建议使用原创拍摄或购买正版图库。",
            "risk_level": "medium",
            "domain": "design/poster",
            "type": "risk",
        },
        {
            "id": "risk_food_price_display",
            "trigger": ["价格", "促销"],
            "condition": "海报中包含价格信息",
            "summary": "价格宣传需遵守《广告法》，不得虚假宣传或价格欺诈。建议标注'以店内实际价格为准'。",
            "risk_level": "medium",
            "domain": "design/poster",
            "type": "compliance",
        },
    ],
)


# ========== 预置领域注册表 ==========

BUILTIN_DOMAINS: dict[str, DomainDefinition] = {
    "software/wechat-miniapp": SOFTWARE_WEAPP_DOMAIN,
    "design/poster/food": DESIGN_POSTER_FOOD_DOMAIN,
}
