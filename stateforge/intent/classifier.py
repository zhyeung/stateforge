"""意图分类器 - 基于规则的用户输入意图识别"""

import re
from typing import Optional

from stateforge.intent.models import IntentResult
from stateforge.state.models import StateNode


class IntentClassifier:
    """基于规则的意图分类器
    
    不依赖任何 LLM，仅通过关键词匹配、选项匹配和上下文感知来识别用户意图。
    
    支持的意图类型：
    - confirm: 确认当前节点
    - skip: 跳过当前节点
    - select_option: 从子节点中选择一个
    - modify: 修改节点内容
    - new_feature: 添加新功能
    - dispute: 争议/质疑
    - query_status: 查询状态
    - provide_material: 提供材料/信息
    - vague: 模糊意图（规则匹配失败时的默认值）
    """
    
    # ========== 关键词规则集 ==========
    
    # 确认类关键词
    CONFIRM_KEYWORDWORDS = {
        "zh": ["确认", "确定", "好的", "可以", "同意", "没错", "对", "是的", 
               "ok", "okay", "行", "没问题", "通过", "批准"],
        "en": ["confirm", "yes", "agree", "approve", "correct", "right", "ok", "okay"]
    }
    
    # 跳过类关键词
    SKIP_KEYWORDS = {
        "zh": ["跳过", "忽略", "不要", "不需要", "取消", "略过", "下一个"],
        "en": ["skip", "ignore", "pass", "next", "no need", "cancel"]
    }
    
    # 修改类关键词
    MODIFY_KEYWORDS = {
        "zh": ["修改", "改", "调整", "变更", "更新", "优化", "改进", "替换"],
        "en": ["modify", "change", "update", "adjust", "edit", "revise", "fix"]
    }
    
    # 新功能类关键词
    NEW_FEATURE_KEYWORDS = {
        "zh": ["新增", "添加", "增加", "新加", "补充", "再加一个", "还要"],
        "en": ["add", "new", "create", "include", "also need", "want to add"]
    }
    
    # 争议类关键词
    DISPUTE_KEYWORDS = {
        "zh": ["不对", "错误", "有问题", "质疑", "不同意", "反对", "不合理", "为什么"],
        "en": ["wrong", "disagree", "question", "why", "incorrect", "problem"]
    }
    
    # 查询状态类关键词
    QUERY_STATUS_KEYWORDS = {
        "zh": ["状态", "进度", "完成", "还剩", "还有多少", "确认了多少", "确认了几个", "目前"],
        "en": ["status", "progress", "how many", "remaining", "current", "done"]
    }
    
    # 提供材料类关键词
    PROVIDE_MATERIAL_KEYWORDS = {
        "zh": ["提供", "上传", "提交", "给你", "这是", "附件", "文档", "资料"],
        "en": ["provide", "upload", "submit", "here is", "attachment", "document"]
    }
    
    def __init__(self):
        """初始化意图分类器"""
        pass
    
    def classify(self, text: str, focus_node: Optional[StateNode] = None, 
                 history: list[str] = None) -> IntentResult:
        """分类用户输入的意图
        
        Args:
            text: 用户输入文本
            focus_node: 当前焦点节点（可选）
            history: 对话历史（预留，当前未使用）
            
        Returns:
            IntentResult: 意图分类结果
        """
        if history is None:
            history = []
        
        # 先尝试规则匹配
        rule_result = self.classify_by_rules(text, focus_node)
        
        if rule_result is not None:
            return rule_result
        
        # 规则匹配失败，返回 vague
        return IntentResult(intent="vague", confidence=0.0, metadata={"reason": "no_rule_matched"})
    
    def classify_by_rules(self, text: str, focus_node: Optional[StateNode] = None) -> Optional[IntentResult]:
        """基于规则进行意图分类
        
        Args:
            text: 用户输入文本
            focus_node: 当前焦点节点（可选）
            
        Returns:
            IntentResult 或 None（如果无法匹配）
        """
        # 处理空输入
        if not text or not text.strip():
            return IntentResult(intent="vague", confidence=0.0, metadata={"reason": "empty_input"})
        
        text_lower = text.lower().strip()
        
        # 1. 检查是否是"好的，但是..."这类边界情况
        if self._is_conditional_confirm(text_lower):
            # 有条件确认，视为 modify
            return IntentResult(
                intent="modify",
                confidence=0.7,
                metadata={"pattern": "conditional_confirm"}
            )
        
        # 2. 如果有焦点节点，尝试选项匹配（高优先级）
        if focus_node and focus_node.children:
            option_match = self._match_option(text_lower, focus_node.children)
            if option_match:
                return option_match
        
        # 3. 先检查否定/争议类关键词（避免被确认类误匹配）
        dispute_match = self._match_dispute_keywords(text_lower)
        if dispute_match:
            return dispute_match
        
        # 3.5 查询状态优先检查（必须在 confirm 之前，避免"确认了多少"被误匹配为 confirm）
        query_status_match = self._match_query_status_keywords(text_lower)
        if query_status_match:
            return query_status_match
        
        # 4. 关键词匹配（按优先级）
        # 高优先级：明确的确认/跳过
        high_priority = self._match_high_priority_keywords(text_lower, focus_node)
        if high_priority:
            return high_priority
        
        # 中优先级：其他意图
        medium_priority = self._match_medium_priority_keywords(text_lower)
        if medium_priority:
            return medium_priority
        
        # 5. 无焦点节点时的特殊处理
        if focus_node is None:
            # 没有焦点节点时，即使是"好的"也视为 vague
            if self._has_confirm_keywords(text_lower):
                return IntentResult(
                    intent="vague",
                    confidence=0.0,
                    metadata={"reason": "no_focus_node"}
                )
        
        return None
    
    def _is_conditional_confirm(self, text: str) -> bool:
        """检查是否是有条件确认（如"好的，但是..."）"""
        conditional_patterns = [
            r"好的.*但是",
            r"可以.*不过",
            r"确认.*但",
            r"同意.*可是",
            r"yes.*but",
            r"ok.*however",
            r"okay.*but"
        ]
        
        for pattern in conditional_patterns:
            if re.search(pattern, text):
                return True
        
        return False
    
    def _match_option(self, text: str, children: list[StateNode]) -> Optional[IntentResult]:
        """尝试匹配子节点选项
        
        Args:
            text: 用户输入文本
            children: 子节点列表
            
        Returns:
            如果匹配成功返回 IntentResult，否则返回 None
        """
        for child in children:
            child_name_lower = child.name.lower()
            child_desc_lower = child.description.lower()
            
            # 精确匹配节点名称或描述（忽略大小写）
            if child_name_lower in text or text in child_name_lower:
                return IntentResult(
                    intent="select_option",
                    confidence=0.9,
                    metadata={
                        "matched_option": child.name,
                        "option_id": child.id
                    }
                )
            
            if child_desc_lower and child_desc_lower in text:
                return IntentResult(
                    intent="select_option",
                    confidence=0.9,
                    metadata={
                        "matched_option": child.name,
                        "option_id": child.id,
                        "matched_description": child.description
                    }
                )
            
            # 模糊匹配：检查节点名称的关键词是否在输入中
            child_name_words = child_name_lower.split()
            for word in child_name_words:
                if len(word) > 2 and word in text:  # 避免单字符误匹配
                    return IntentResult(
                        intent="select_option",
                        confidence=0.7,
                        metadata={
                            "matched_option": child.name,
                            "option_id": child.id,
                            "matched_word": word
                        }
                    )
        
        return None
    
    def _match_dispute_keywords(self, text: str) -> Optional[IntentResult]:
        """匹配争议类关键词（高优先级，避免被确认类误匹配）
        
        Args:
            text: 用户输入文本
            
        Returns:
            如果匹配成功返回 IntentResult，否则返回 None
        """
        if self._has_keywords(text, self.DISPUTE_KEYWORDS):
            return IntentResult(
                intent="dispute",
                confidence=0.8,
                metadata={"matched_keywords": self._get_matched_keywords(text, "dispute")}
            )
        
        return None
    
    def _match_query_status_keywords(self, text: str) -> Optional[IntentResult]:
        """匹配查询状态类关键词（需在 confirm 之前检查，避免"确认了多少"被误匹配）
        
        Args:
            text: 用户输入文本
            
        Returns:
            如果匹配成功返回 IntentResult，否则返回 None
        """
        if self._has_keywords(text, self.QUERY_STATUS_KEYWORDS):
            return IntentResult(
                intent="query_status",
                confidence=0.7,
                metadata={"matched_keywords": self._get_matched_keywords(text, "query_status")}
            )
        
        return None
    
    def _match_high_priority_keywords(self, text: str, focus_node: Optional[StateNode]) -> Optional[IntentResult]:
        """匹配高优先级关键词（确认/跳过）
        
        Args:
            text: 用户输入文本
            focus_node: 焦点节点（用于判断是否有上下文）
            
        Returns:
            如果匹配成功返回 IntentResult，否则返回 None
        """
        # 确认类关键词
        if self._has_confirm_keywords(text):
            # 有焦点节点时才认为是 confirm
            if focus_node is not None:
                return IntentResult(
                    intent="confirm",
                    confidence=0.8,
                    metadata={"matched_keywords": self._get_matched_keywords(text, "confirm")}
                )
            else:
                # 无焦点节点时，返回 vague
                return IntentResult(
                    intent="vague",
                    confidence=0.0,
                    metadata={"reason": "no_focus_node_for_confirm"}
                )
        
        # 跳过类关键词
        if self._has_skip_keywords(text):
            if focus_node is not None:
                return IntentResult(
                    intent="skip",
                    confidence=0.85,
                    metadata={"matched_keywords": self._get_matched_keywords(text, "skip")}
                )
        
        return None
    
    def _match_medium_priority_keywords(self, text: str) -> Optional[IntentResult]:
        """匹配中优先级关键词（修改/新增/争议/查询/提供材料）
        
        Args:
            text: 用户输入文本
            
        Returns:
            如果匹配成功返回 IntentResult，否则返回 None
        """
        # 修改类
        if self._has_keywords(text, self.MODIFY_KEYWORDS):
            return IntentResult(
                intent="modify",
                confidence=0.75,
                metadata={"matched_keywords": self._get_matched_keywords(text, "modify")}
            )
        
        # 新功能类
        if self._has_keywords(text, self.NEW_FEATURE_KEYWORDS):
            return IntentResult(
                intent="new_feature",
                confidence=0.75,
                metadata={"matched_keywords": self._get_matched_keywords(text, "new_feature")}
            )
        
        # 争议类
        if self._has_keywords(text, self.DISPUTE_KEYWORDS):
            return IntentResult(
                intent="dispute",
                confidence=0.8,
                metadata={"matched_keywords": self._get_matched_keywords(text, "dispute")}
            )
        
        
        # 提供材料类
        if self._has_keywords(text, self.PROVIDE_MATERIAL_KEYWORDS):
            return IntentResult(
                intent="provide_material",
                confidence=0.75,
                metadata={"matched_keywords": self._get_matched_keywords(text, "provide_material")}
            )
        
        return None
    
    def _has_confirm_keywords(self, text: str) -> bool:
        """检查是否包含确认类关键词"""
        return self._has_keywords(text, self.CONFIRM_KEYWORDWORDS)
    
    def _has_skip_keywords(self, text: str) -> bool:
        """检查是否包含跳过类关键词"""
        return self._has_keywords(text, self.SKIP_KEYWORDS)
    
    def _has_keywords(self, text: str, keyword_dict: dict[str, list[str]]) -> bool:
        """检查文本是否包含指定类别的关键词
        
        Args:
            text: 用户输入文本
            keyword_dict: 关键词字典 {"zh": [...], "en": [...]}
            
        Returns:
            是否匹配
        """
        text_lower = text.lower()
        
        for lang, keywords in keyword_dict.items():
            # 先按长度降序排序，优先匹配长关键词
            sorted_keywords = sorted(keywords, key=len, reverse=True)
            
            for keyword in sorted_keywords:
                keyword_lower = keyword.lower()
                
                if lang == "zh":
                    # 中文：直接子字符串匹配（已按长度排序，长的优先）
                    if keyword_lower in text_lower:
                        return True
                else:
                    # 英文：使用单词边界匹配
                    if re.search(r'\b' + re.escape(keyword_lower) + r'\b', text_lower):
                        return True
        
        return False
    
    def _is_word_boundary_match(self, text: str, keyword: str) -> bool:
        """检查中文关键词是否在文本中有边界匹配（已废弃，保留用于兼容）"""
        return keyword in text
    
    def _get_matched_keywords(self, text: str, category: str) -> list[str]:
        """获取匹配的关键词列表
        
        Args:
            text: 用户输入文本
            category: 关键词类别
            
        Returns:
            匹配的关键词列表
        """
        keyword_map = {
            "confirm": self.CONFIRM_KEYWORDWORDS,
            "skip": self.SKIP_KEYWORDS,
            "modify": self.MODIFY_KEYWORDS,
            "new_feature": self.NEW_FEATURE_KEYWORDS,
            "dispute": self.DISPUTE_KEYWORDS,
            "query_status": self.QUERY_STATUS_KEYWORDS,
            "provide_material": self.PROVIDE_MATERIAL_KEYWORDS
        }
        
        keyword_dict = keyword_map.get(category, {})
        matched = []
        text_lower = text.lower()
        
        for lang, keywords in keyword_dict.items():
            for keyword in keywords:
                if keyword.lower() in text_lower:
                    matched.append(keyword)
        
        return matched
