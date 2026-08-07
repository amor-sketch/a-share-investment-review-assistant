import json
from typing import Any
from urllib.request import Request, urlopen

from app.db.models import DataSourceConfig


class AiGatewayError(RuntimeError):
    pass


class OpenAiCompatibleGateway:
    def generate(
        self,
        *,
        config: DataSourceConfig,
        secret: str,
        purpose: str,
        prompt: str,
        source_context: list[dict[str, str]],
    ) -> tuple[dict[str, Any], str | None]:
        if not config.base_url or not config.model:
            raise AiGatewayError("AI接口地址或模型未配置")
        endpoint = config.base_url.rstrip("/")
        if not endpoint.endswith("/chat/completions"):
            endpoint += "/chat/completions"
        system = (
            "你是A股投资记录整理助手，只能基于用户提供的材料整理事实、反方证据、"
            "不确定性和待核实问题。不得荐股、预测收益、给出买卖指令，也不得把缺失"
            "信息补写成事实。请仅返回JSON对象，字段为summary、evidence_for、"
            "evidence_against、uncertainties、questions、citations。citations中的"
            "source_id必须来自用户提供的来源。"
        )
        body = {
            "model": config.model,
            "temperature": 0.2,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system},
                {
                    "role": "user",
                    "content": json.dumps(
                        {
                            "purpose": purpose,
                            "request": prompt,
                            "sources": source_context,
                        },
                        ensure_ascii=False,
                    ),
                },
            ],
        }
        request = Request(
            endpoint,
            data=json.dumps(body).encode(),
            headers={
                "Authorization": f"Bearer {secret}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urlopen(request, timeout=60) as response:  # noqa: S310
                result: dict[str, Any] = json.loads(response.read().decode())
            content = result["choices"][0]["message"]["content"]
            if not isinstance(content, str):
                raise AiGatewayError("AI响应内容格式无效")
            cleaned = content.strip()
            if cleaned.startswith("```"):
                cleaned = cleaned.removeprefix("```json").removeprefix("```")
                cleaned = cleaned.removesuffix("```").strip()
            output = json.loads(cleaned)
            if not isinstance(output, dict):
                raise AiGatewayError("AI响应不是JSON对象")
            model_version = result.get("model")
            return output, str(model_version) if model_version else None
        except AiGatewayError:
            raise
        except Exception as exc:
            raise AiGatewayError("AI服务调用失败") from exc


def get_ai_gateway() -> OpenAiCompatibleGateway:
    return OpenAiCompatibleGateway()
