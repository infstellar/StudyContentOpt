# LLM Debug Trace 序列化告警说明

## 背景

项目最近在执行 `slide_understanding` 这类 structured output 调用时，出现了如下告警：

```text
Pydantic serializer warnings:
  PydanticSerializationUnexpectedValue: Expected `none` - serialized value may not be as expected [field_name='parsed', input_value=SlideUnderstandingResult(...)]
  PydanticSerializationUnexpectedValue: Expected `ResponseOutputRefusal` - serialized value may not be as expected [field_name='content', input_value=ParsedResponseOutputText(...)]
  PydanticSerializationUnexpectedValue: Expected `ParsedResponseFunctionToolCall` - serialized value may not be as expected [field_name='output', input_value=ParsedResponseOutputMessage(...)]
  ...
```

从表面上看，这像是“模型输出坏了”或者“Pydantic 校验失败了”。但结合项目当前调用链和 trace 落盘逻辑来看，这些告警更准确地说是：

- **调试 trace 在序列化第三方 SDK 对象时触发的 serializer warning**
- **并不等价于业务结果对象校验失败**
- **通常不会影响最终 structured 结果的返回与缓存写入**

这份文档的目标，是把这个问题拆清楚，并解释为什么后续建议把调试序列化改成“项目 schema 深序列化，第三方对象摘要化”。

## 先说结论

这次告警的核心问题不是：

- 模型没有返回结构化结果
- 业务 schema 本身不合法
- 缓存文件已经被写坏

而是：

- provider 层为了写 `llm_debug` trace，会把原始响应对象递归转成 JSON
- 当前实现只要看到 `pydantic.BaseModel`，就直接做 `model_dump(mode="json")`
- OpenAI SDK 的 `ParsedResponse*` 对象内部带有泛型、联合类型和运行时派生对象
- Pydantic 在序列化这类对象时，会发现“声明类型”和“运行时实际对象”不完全一致，于是发出 warning

因此，这更像是：

- **调试序列化边界设计得过宽**
- 而不是
- **业务 structured output 逻辑本身失败**

## 相关调用链

当前 structured 调用统一入口是：

- `src/study_content_opt/providers/llm_cache.py`
- 入口函数：`invoke_structured_output_with_cache(...)`

在一次 structured 调用中，provider 层大致会经历下面这条链路：

```text
业务节点
  -> invoke_structured_output_with_cache(...)
    -> 原生 structured invoke / streaming fallback / 其他修复策略
    -> 记录 debug trace event
    -> 把 event 写入 .cache/llm_debug/<operation_name>/*.json
```

其中，debug trace 事件的原始响应和异常对象，会经过：

- `_append_debug_trace_event(...)`
- `_serialize_debug_payload(...)`

当前关键逻辑在：

- `src/study_content_opt/providers/llm_cache.py`

简化后相当于：

```python
if isinstance(payload, BaseModel):
    return payload.model_dump(mode="json")
```

也就是说，只要某个对象是 `pydantic.BaseModel`，当前实现就会尝试把它完整展开成 JSON。

## 告警到底在抱怨什么

Pydantic 的这类 warning 不是在说“这个对象不能用”，而是在说：

- “这个字段原本声明期望的是某种类型”
- “但你现在塞给我要序列化的，是另一个更具体、或不完全匹配的运行时对象”
- “我还是尽量帮你序列化，但结果可能不完全符合这个字段声明时的预期”

换句话说，这是一个：

- **序列化期的类型预期不一致告警**

而不是：

- **模型调用阶段的硬错误**

## 为什么会出现在 OpenAI SDK 的 ParsedResponse 上

OpenAI SDK 里的 `ParsedResponse` 不是一个普通的扁平对象，它内部是多层泛型和联合类型。

例如在 SDK 中可以看到类似定义：

- `ParsedResponseOutputText[ContentType]`
- `ParsedResponseOutputMessage[ContentType]`
- `ParsedResponse[ContentType]`

它们的特点是：

1. 字段声明里大量使用 `Union[...]`
2. 通过 `discriminator="type"` 区分不同分支
3. 某些字段在基类里定义得比较宽泛，而运行时塞进去的是带泛型参数的派生对象
4. `parsed` 字段又可能挂着项目自定义的 schema 对象，比如 `SlideUnderstandingResult`

这就会出现一种情况：

- SDK 字段声明视角认为：
  - `content` 里应该是某些基础响应类型
  - `output` 里应该是某个联合类型中的成员
- 运行时实际对象却是：
  - `ParsedResponseOutputText[SlideUnderstandingResult]`
  - `ParsedResponseOutputMessage[SlideUnderstandingResult]`
  - `parsed=SlideUnderstandingResult(...)`

对业务来说，这样的对象是正常的。

但对 Pydantic 的“严格按声明类型做 JSON 序列化”来说，这会触发：

- `PydanticSerializationUnexpectedValue`

也就是这次看到的 warning。

## 为什么 warning 看起来像“结果有问题”

这次 warning 最容易让人困惑的地方有两个。

### 1. 它出现在真正成功调用之后

日志里往往先看到：

- `Executed structured model invocation`

然后才看到 serializer warning。

这很容易误导成：

- “是不是模型已经成功了，但结果对象还是坏的？”

实际上更常见的真实顺序是：

```text
模型调用成功
  -> provider 得到 structured 结果
  -> provider 尝试写 debug trace
  -> trace 在序列化第三方 SDK 对象时打 warning
```

所以 warning 发生的位置，不是在“模型产出业务结果”的地方，而是在“调试记录落盘”的地方。

### 2. warning 文案里出现了业务对象名字

比如：

- `parsed=SlideUnderstandingResult(...)`

这会让人误以为：

- “是不是 `SlideUnderstandingResult` 不能序列化？”

但这里真正的问题不是 `SlideUnderstandingResult` 本身。

真正的问题是：

- 一个第三方 SDK 泛型对象内部挂着 `SlideUnderstandingResult`
- Pydantic 在序列化那个第三方对象时，发现字段预期和运行时对象不完全对齐
- 所以把 warning 关联到了 `parsed` 字段上

因此，看到业务 schema 名字不代表业务 schema 有错，只代表它被嵌进了一个更复杂的 SDK 包装对象里。

## 为什么通常不影响最终业务结果

这个问题通常不影响最终业务返回，原因是项目里真正关键的“业务结构化结果”走的是另一条链路。

### 业务成功返回依赖的是本地 schema 校验

当前 structured 调用成功时，provider 会做类似逻辑：

```text
raw_response_payload
  -> schema.model_validate(...)
  -> 得到项目自己的 StructuredResponseT
```

例如：

- `SlideUnderstandingResult`
- 分段结果 schema
- composition 结果 schema

这一步如果成功，业务侧拿到的是项目自己的 schema 对象，而不是 OpenAI SDK 的 `ParsedResponse` 树。

### 缓存写入写的是项目 schema 的 dump

缓存层最终落盘时，写入的是：

- `result.model_dump(mode="json")`

这里的 `result` 是项目自己的 structured schema，不是第三方 SDK 的完整响应对象。

所以这次 warning 通常不会直接污染：

- 业务返回值
- 业务缓存文件

它主要影响的是：

- `llm_debug` trace 的序列化过程

### trace 里真正容易出问题的是“原始响应对象快照”

当前 trace 会尝试记录：

- `request_payload`
- `raw_response_payload`
- `error_payload`

其中最容易触发 warning 的，正是：

- 第三方 SDK 返回的 parsed response 对象
- 异常对象里的 `llm_output`

这些对象非常适合“诊断时看摘要”，但不一定适合“完整深度 JSON 展开”。

## 当前实现真正的问题是什么

当前实现最大的问题，不是“没有序列化”，而是：

- **把所有 `BaseModel` 都当成同一类对象处理**

但实际上，`BaseModel` 里混着至少三种本质不同的对象：

### 1. 项目自己的业务 schema

例如：

- `SlideUnderstandingResult`
- 各类 segmentation / composition 结果

特点：

- 字段结构由项目自己维护
- 语义稳定
- 本来就应该完整落盘
- 适合深序列化

### 2. LangChain message 对象

例如：

- `HumanMessage`
- `AIMessage`
- `SystemMessage`

特点：

- 对排障真正重要的是消息内容、metadata 和 role
- 不需要保留内部实现细节
- 更适合“消息语义级别”的自定义序列化

### 3. 第三方 SDK 响应模型

例如：

- OpenAI SDK 的 `ParsedResponse*`
- 各种 `ResponseOutput*`

特点：

- 内部结构复杂
- 类型系统大量依赖联合类型和泛型
- 随 SDK 版本升级可能变化
- 深序列化非常脆弱
- 更适合“诊断摘要化”，不适合“完整对象快照”

把这三类对象一律走 `model_dump(mode="json")`，就是本次 warning 的根因之一。

## 什么叫“项目 schema 深序列化，第三方对象摘要化”

这句话的本质，是在给 debug trace 的序列化逻辑划一条边界。

### 深序列化

深序列化的意思是：

- 尽可能完整保留对象字段
- 保持和业务 schema 一致的 JSON 结构
- 适合写缓存、写最终结果、写稳定 trace

典型适用对象：

- 项目自己的 structured result schema

例如：

```json
{
  "vlm_summary": "...",
  "visual_entities": ["..."],
  "formula_notes": [],
  "slide_type": "other",
  "visual_content_type": "graphic_rich",
  "confidence": 0.08
}
```

这种数据本来就是项目定义的目标输出，完整保存价值很高。

### 摘要化

摘要化的意思是：

- 不尝试保留对象的全部内部层次
- 只提取排障真正需要的关键信息
- 把复杂对象变成更稳定、更小、更可读的 JSON 摘要

典型适用对象：

- 第三方 SDK response / parsed object
- 各类异常对象里的复杂原始负载

例如，OpenAI SDK 的 `ParsedResponseOutputMessage` 不一定要完整 dump 成一大棵树。
更有价值的摘要可能是：

```json
{
  "sdk_type": "ParsedResponseOutputMessage",
  "module": "openai.types.responses.parsed_response",
  "id": "msg_123",
  "status": "completed",
  "role": "assistant",
  "content_summary": [
    {
      "type": "output_text",
      "text_preview": "{...}",
      "has_parsed": true,
      "parsed_type": "SlideUnderstandingResult"
    }
  ]
}
```

这个摘要已经足够回答很多排障问题：

- 这是不是 message 类型
- 它有没有文本输出
- 它是不是带了 parsed
- parsed 的目标 schema 是什么

但又避免把整棵第三方对象树都强行展开。

## 为什么要按“信任边界”划分

这里可以把序列化对象分成两边。

### 可完全信任的一边

- 项目自己定义的 schema
- 结构稳定
- 字段语义明确
- 升级风险主要由项目自己控制

这类对象适合：

- 深序列化
- 用于缓存
- 用于最终结果 trace

### 不应完全信任的一边

- OpenAI SDK
- LangChain SDK
- 其他 provider SDK

这里的“不完全信任”不是说这些库不可靠，而是说：

- 它们的内部对象结构不是为本项目 trace 格式设计的
- 它们升级后字段结构可能改变
- 它们内部联合类型和泛型细节对本项目诊断价值有限

这类对象更适合：

- 摘要化
- 只抽取关键字段
- 尽量不要依赖其内部层次结构的稳定性

## 一个更准确的序列化分层模型

后续如果要优化 `_serialize_debug_payload(...)`，更合理的思路不是继续把“所有 `BaseModel`”一把抓，而是改成分层判断：

```text
if payload 是项目自有 schema:
    深序列化
elif payload 是 LangChain message:
    消息语义级摘要
elif payload 是第三方 SDK BaseModel:
    响应摘要化
elif payload 是 Exception:
    异常摘要 + 递归处理 llm_output
else:
    走现有基础递归逻辑
```

这样做的好处是：

- 项目结果仍然完整保留
- 第三方对象不再触发一堆 serializer warning
- trace 结构更稳定
- trace 文件体积更小
- 排障时更容易读

## 为什么“只对项目 schema 深序列化”是合理的

因为真正高价值、且长期稳定的数据，正是业务 schema 自身。

具体来说，这类对象满足几个条件：

1. 它们就是业务逻辑最终关心的结果
2. 字段命名和语义由项目自己定义
3. 这些字段通常已经过 `model_validate(...)`
4. 它们本来就会进入缓存和业务流程

所以对这些对象深序列化，既稳定，又有价值。

## 为什么“对第三方 SDK 对象摘要化”更合理

因为第三方对象在 trace 里的价值，更多是“诊断上下文”，不是“最终业务结果”。

对于这类对象，我们通常只想知道：

- 它是什么对象
- 它属于哪个 SDK 模块
- 关键状态字段是什么
- 有没有文本输出
- 有没有 parsed
- parsed 的类型是什么
- 是否带错误信息
- token / usage / id / status 等诊断字段

我们通常并不需要：

- 这个 SDK 对象内部每一层联合类型是如何嵌套的
- 每个内部 item 的完整 Pydantic 表达
- 所有中间包装层的原样镜像

因此，摘要化反而更符合 trace 的目标。

## 这种分层策略带来的直接收益

### 1. 告警会显著减少

最直接的收益就是：

- 不再频繁触发 `PydanticSerializationUnexpectedValue`

因为不再要求 Pydantic 去“完整展开一个复杂的第三方泛型对象树”。

### 2. trace 更稳定

如果未来升级：

- OpenAI SDK
- LangChain
- Pydantic

摘要化策略通常只依赖少量稳定字段，比如：

- `id`
- `status`
- `model`
- `role`
- `type`

这比依赖第三方对象的完整内部结构稳定得多。

### 3. trace 更可读

当前若完整 dump 第三方 parsed response，trace 很容易出现：

- 字段很多
- 层级很深
- 噪音很大
- 很难一眼看到真正有价值的信息

摘要化之后，trace 更像：

- 一份结构化诊断报告

而不是：

- 一份第三方 SDK 的内存快照

### 4. trace 文件会更小

这在高频 structured 调用场景里也很重要。

特别是：

- `slide_understanding`
- segmentation
- composition

这些调用次数一多，`llm_debug` 目录会快速膨胀。摘要化能明显降低体积。

## 需要注意的边界

“摘要化”并不意味着“信息丢到没法排障”。

设计摘要结构时，仍然要保留足够的诊断信息。

对于第三方 SDK response，建议至少保留：

- `sdk_type`
- `module`
- `id`
- `status`
- `role`
- `type`
- `model`
- `created_at`
- `usage`
- `error`
- `content_summary`
- `has_parsed`
- `parsed_type`

如果 `parsed` 本身是项目 schema，则可以进一步：

- 对 `parsed` 单独深序列化

也就是说：

- 第三方外壳摘要化
- 真正的项目业务结果继续完整保留

这是一个折中而清晰的边界。

## 一个简单类比

可以把当前问题理解成：

- 我们想把一次医院问诊过程存档

真正长期有价值的是：

- 医生最终写下的诊断结果
- 化验报告关键指标
- 最终用药方案

而不是：

- 医院挂号系统内部数据库对象的完整内存结构
- 排队系统内部的所有包装层

项目 schema 更像：

- 医生最终签字的诊断结论

第三方 SDK 对象更像：

- 医院内部系统传递诊断时的包装数据结构

前者适合完整保存。
后者更适合保留摘要和关键元数据。

## 对本项目的实际含义

对于本项目，建议把 debug trace 的目标明确成：

- **保留足够的排障信息**
- **避免依赖第三方 SDK 内部对象结构**
- **完整保存项目自己的业务结构化结果**

因此，后续更推荐的方向是：

1. 项目 schema：
   - 继续深序列化
2. LangChain message：
   - 继续按消息语义自定义序列化
3. OpenAI / Gemini / 其他第三方 SDK BaseModel：
   - 统一走保守摘要化
4. Exception：
   - 保留 `type`、`message`、关键附加字段
   - 若 `llm_output` 是第三方对象，则继续走摘要化

## 最后总结

这次 warning 的本质不是：

- structured output 本身失败
- 项目 schema 本身有问题

而是：

- 调试 trace 在序列化第三方 SDK 泛型响应对象时，采用了过于激进的深序列化策略

因此，后续提出“只对项目自己的 schema 深序列化；对 LangChain/OpenAI SDK 的 message/response 对象改成更保守的摘要序列化”，其本质是在做一件事：

- **给调试序列化建立清晰的信任边界**

这个边界一旦建立，项目会同时获得：

- 更少的 serializer warning
- 更稳定的 trace 结构
- 更小、更清晰的调试文件
- 更明确的“业务结果”和“第三方包装对象”区分

## 相关文件

- `src/study_content_opt/providers/llm_cache.py`
- `.venv/lib/python3.12/site-packages/openai/types/responses/parsed_response.py`
- `docs/openai_streaming_structured_compat.md`
