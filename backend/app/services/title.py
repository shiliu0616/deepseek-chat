def make_auto_title(content: str, max_length: int = 30) -> str:
    """从首条用户消息生成会话标题：压缩空白，截取前 max_length 个字符。"""
    text = " ".join(content.split())
    if len(text) <= max_length:
        return text or "新对话"
    return text[:max_length] + "…"
