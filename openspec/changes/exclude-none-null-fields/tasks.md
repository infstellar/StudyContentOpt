## 1. 最终产物序列化

- [ ] 1.1 调整 assembly 落盘 `learning_material.json` 的序列化参数，使值为 `None` 的可选字段在新产物中被省略
- [ ] 1.2 补充或更新 assembly 相关测试，验证新生成产物不会把空 optional 字段写成显式 `null`

## 2. Viewer API 对齐

- [ ] 2.1 调整 viewer/BFF 的 typed FastAPI 路由配置，使响应 JSON 同样省略值为 `None` 的可选字段
- [ ] 2.2 补充 API 测试，验证 typed 接口的新输出形态，以及历史显式 `null` 产物仍可正常读取

## 3. 回归验证

- [ ] 3.1 运行与 assembly 落盘、viewer API 相关的 pytest 用例，确认前端消费链路不会因 optional 字段缺失而回退失败
- [ ] 3.2 抽查一个包含 `explanation` / `omission_reason` 等互斥 optional 字段的样例产物，确认输出 JSON 更精简且语义不变
