"""领域扩展模块测试

测试 DomainDefinition、DomainBuilder 和 BUILTIN_DOMAINS。
"""

import pytest

from stateforge.domain.schemas import (
    DomainDefinition,
    BUILTIN_DOMAINS,
    SOFTWARE_WEAPP_DOMAIN,
    DESIGN_POSTER_FOOD_DOMAIN,
)
from stateforge.domain.builder import DomainBuilder
from stateforge.providers.mock_llm import MockLLMProvider


class TestDomainDefinition:
    """DomainDefinition 模型测试"""

    def test_create_software_domain(self):
        """创建软件领域定义"""
        domain = SOFTWARE_WEAPP_DOMAIN

        assert domain.domain_id == "software/wechat-miniapp"
        assert domain.name == "微信小程序"
        assert domain.parent_domain == "software"
        assert len(domain.required_certifications) >= 1
        assert "root" in domain.state_tree_skeleton

    def test_create_design_domain(self):
        """创建设计领域定义"""
        domain = DESIGN_POSTER_FOOD_DOMAIN

        assert domain.domain_id == "design/poster/food"
        assert domain.name == "餐饮海报设计"
        assert len(domain.l1_cards) >= 2
        assert len(domain.required_certifications) >= 1

    def test_builtin_domains_registry(self):
        """预置领域注册表"""
        assert "software/wechat-miniapp" in BUILTIN_DOMAINS
        assert "design/poster/food" in BUILTIN_DOMAINS
        assert isinstance(BUILTIN_DOMAINS["software/wechat-miniapp"], DomainDefinition)

    def test_software_skeleton_structure(self):
        """软件领域骨架结构"""
        skeleton = SOFTWARE_WEAPP_DOMAIN.state_tree_skeleton
        root = skeleton["root"]

        assert root["level"] == "L1"
        assert len(root["children"]) >= 2  # 至少 2 个 L1 模块
        first_child = root["children"][0]
        assert first_child["level"] == "L1"

    def test_design_skeleton_structure(self):
        """设计领域骨架结构"""
        skeleton = DESIGN_POSTER_FOOD_DOMAIN.state_tree_skeleton
        root = skeleton["root"]

        assert root["level"] == "L1"
        children = root["children"]
        assert len(children) >= 3  # 餐饮海报 >= 3 个 L1 模块


class TestDomainBuilder:
    """DomainBuilder 测试"""

    @pytest.fixture
    def builder(self):
        return DomainBuilder(MockLLMProvider(role="explorer"))

    async def test_generate_skeleton_basic(self, builder):
        """生成基本骨架（MockLLM）"""
        definition = await builder.generate_skeleton(
            domain_name="测试领域",
            domain_id="test/domain",
            description="测试用领域",
        )

        assert isinstance(definition, DomainDefinition)
        assert definition.domain_id
        assert definition.name

    async def test_generate_skeleton_with_references(self, builder):
        """带参考项目生成骨架"""
        definition = await builder.generate_skeleton(
            domain_name="餐饮海报设计",
            domain_id="design/poster/food",
            references=[
                {"name": "火锅店海报", "summary": "需要突出食材和价格"},
                {"name": "日料店海报", "summary": "日式风格，突出新鲜"},
            ],
        )

        assert isinstance(definition, DomainDefinition)

    def test_validate_valid_domain(self, builder):
        """验证有效领域定义"""
        issues = builder.validate_skeleton(SOFTWARE_WEAPP_DOMAIN)
        # 骨架应通过（l1_cards 警告不计，因为卡片从 RAG 独立加载）
        skeleton_issues = [i for i in issues if "卡片" not in i]
        assert skeleton_issues == []

    def test_validate_invalid_domain(self, builder):
        """验证无效领域定义"""
        bad_domain = DomainDefinition(
            domain_id="",
            name="",
            state_tree_skeleton={},
            l1_cards=[],
        )

        issues = builder.validate_skeleton(bad_domain)
        assert len(issues) >= 2  # 至少缺少 domain_id 和 name

    def test_validate_few_cards(self, builder):
        """风险卡片不足的警告"""
        skeleton = SOFTWARE_WEAPP_DOMAIN.state_tree_skeleton
        few_cards_domain = DomainDefinition(
            domain_id="test/id",
            name="测试领域",
            state_tree_skeleton=skeleton,
            l1_cards=[],  # 0 张卡片 — 触发警告
        )

        issues = builder.validate_skeleton(few_cards_domain)
        assert len(issues) >= 1
        assert "不足" in issues[0]
