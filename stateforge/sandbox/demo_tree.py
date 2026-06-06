"""演示用 State 树 — 微信商城

硬编码一棵微信商城的确认需求树，用于交互演示。
L3 节点会被 find_next_focus() 自动跳过，用户不会看到。
"""

from stateforge.state.models import StateNode


def build_demo_tree() -> StateNode:
    """构建微信商城演示 State 树

    结构:
        微信商城 (root, L1, confirmed)
        ├── 用户系统 (L1)
        │   ├── 手机号+验证码登录 (L2)
        │   └── 微信授权登录 (L2)
        ├── 商品管理 (L1)
        │   ├── 商品列表 (L2)
        │   ├── 商品详情页 (L2)
        │   └── 分类筛选 (L3, 自动)
        ├── 支付系统 (L1)
        │   ├── 微信支付 (L2)
        │   └── 退款逻辑 (L2)
        └── 按钮样式 (L3, 自动)

    Returns:
        根节点（已设置为 confirmed，从 L1 子节点开始确认流程）
    """
    root = StateNode(
        id="mall_root",
        name="微信商城",
        description="一个完整的微信商城项目，包含用户系统、商品管理和支付功能。",
        level="L1",
        status="confirmed",
        children=[
            StateNode(
                id="feat_user",
                name="用户系统",
                description="用户登录和身份验证模块，支持手机号或微信授权两种方式。",
                level="L1",
                children=[
                    StateNode(
                        id="login_phone",
                        name="手机号+验证码登录",
                        description="用户通过手机号获取短信验证码完成登录。",
                        level="L2",
                    ),
                    StateNode(
                        id="login_wx",
                        name="微信授权登录",
                        description="用户通过微信 OAuth 授权一键登录，无需填写手机号。",
                        level="L2",
                    ),
                ],
            ),
            StateNode(
                id="feat_product",
                name="商品管理",
                description="商品展示和浏览功能，包含列表、详情和分类筛选。",
                level="L1",
                children=[
                    StateNode(
                        id="product_list",
                        name="商品列表",
                        description="以卡片瀑布流展示所有商品，支持上拉加载更多。",
                        level="L2",
                    ),
                    StateNode(
                        id="product_detail",
                        name="商品详情页",
                        description="展示商品大图、价格、规格选择和用户评价。",
                        level="L2",
                    ),
                    StateNode(
                        id="category_filter",
                        name="分类筛选",
                        description="按商品分类标签进行筛选，由后端接口自动填充。",
                        level="L3",
                    ),
                ],
            ),
            StateNode(
                id="feat_payment",
                name="支付系统",
                description="支付和退款处理模块，确保交易安全可靠。",
                level="L1",
                children=[
                    StateNode(
                        id="payment_wx",
                        name="微信支付",
                        description="集成微信 JSAPI 支付，支持小程序和 H5 调起。",
                        level="L2",
                    ),
                    StateNode(
                        id="refund",
                        name="退款逻辑",
                        description="用户发起退款申请后的审核、原路退回和通知流程。",
                        level="L2",
                    ),
                ],
            ),
            StateNode(
                id="button_style",
                name="按钮样式",
                description="全局按钮的圆角、颜色和点击动效，由 UI 组件库自动填充。",
                level="L3",
            ),
        ],
    )
    return root
