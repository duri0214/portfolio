from dataclasses import dataclass, fields


@dataclass(frozen=True)
class ExecutionUsage:
    """観測できたAgentの利用量を保持する。

    Attributes:
        input_tokens: 入力トークン数。未観測ならNone。
        output_tokens: 出力トークン数。未観測ならNone。
        total_tokens: 合計トークン数。未観測ならNone。
        requests: リクエスト数。未観測ならNone。
    """

    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None
    requests: int | None = None

    def __post_init__(self):
        for field in fields(self):
            value = getattr(self, field.name)
            if value is not None and (type(value) is not int or value < 0):
                raise ValueError(f"invalid usage: {field.name}")

    @classmethod
    def from_mapping(cls, values):
        """外部データから有効な観測値だけを取り出す。"""
        values = values if isinstance(values, dict) else {}
        return cls(
            **{
                field.name: value
                for field in fields(cls)
                if type(value := values.get(field.name)) is int and value >= 0
            }
        )

    @classmethod
    def from_stored(cls, values):
        """保存値の不正を未観測と区別して復元する。"""
        if values is None:
            return cls()
        if not isinstance(values, dict):
            raise ValueError("stored usage must be a dictionary or null")
        names = {field.name for field in fields(cls)}
        if values.keys() - names:
            raise ValueError("unknown stored usage fields")
        return cls(**values)

    def add(self, other):
        """観測された項目ごとに加算し、未観測を保持する。"""
        values = {}
        for field in fields(self):
            left = getattr(self, field.name)
            right = getattr(other, field.name)
            values[field.name] = (
                None if left is None and right is None else (left or 0) + (right or 0)
            )
        return type(self)(**values)

    def to_dict(self):
        """未観測の項目を除いた保存用の辞書を返す。"""
        return {
            field.name: value
            for field in fields(self)
            if (value := getattr(self, field.name)) is not None
        }

    def tokens_only(self):
        """Toolのトークン利用量だけを返す。"""
        return type(self)(self.input_tokens, self.output_tokens, self.total_tokens)
