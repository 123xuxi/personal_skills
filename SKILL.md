---
name: init-knowledge-base
description: |
  将人工历史版本的测试用例（.xmind 文件）导入全局知识库，提炼 summary.md 并更新 index.json 和 style.json。
  当用户想要初始化知识库、导入历史用例、将已有 xmind 纳入知识库管理时触发。触发短语包括：
  - "初始化知识库" / "导入历史用例" / "把以往的 xmind 导入知识库"
  - "init knowledge base" / "导入历史版本" / "历史用例入库"
  - "我有以前的 xmind，怎么加进去" / "把旧用例加进知识库"
  输入：一个或多个历史期次的 .xmind 文件路径，以及对应的产品名称和期次名称。
  输出：为每个期次生成 summary.md，更新 index.json 和 style.json，将 .xmind 复制到知识库目录。
---

# 知识库初始化工具

本 skill 将人工撰写的历史版本测试用例（.xmind 文件）批量导入全局知识库，
使 gen-testcases skill 在后续迭代中能感知历史功能边界、风格偏好和回归点。

## 全局知识库位置

```
~/.claude/test-knowledge-base/
├── <产品名称>/
│   ├── index.json
│   ├── style.json
│   └── history/
│       ├── <期次>/
│       │   ├── summary.md        # 本 skill 提炼生成
│       │   └── test_cases.xmind  # 从用户提供路径复制
│       └── ...
```

## 整体流程

```
输入（历史 .xmind 文件）
        │
        ▼
  第一步：确认产品名称
        │
        ▼
  第二步：收集历史期次信息
        │
        ▼
  第三步：逐期次处理（解析 → 提炼 → 写入）
        │
        ▼
  第四步：更新 index.json
        │
        ▼
  第五步：生成/更新 style.json
        │
        ▼
  第六步：输出汇总报告
```

---

## 第一步 — 确认产品名称

- 用户已明确指定 → 直接使用
- 未指定时：
  1. 扫描 `~/.claude/test-knowledge-base/` 列出已有产品
  2. 对话提问："请问这是哪个产品的历史用例？已有产品：[列表]，或输入新产品名称"
  3. 用户选择已有产品或输入新名称

---

## 第二步 — 收集历史期次信息

对用户提供的每个 .xmind 文件，确认：
- **期次名称**：如 `2025-03`、`v1.2`、`Q1迭代`
  - 用户已指定 → 直接使用
  - 未指定 → 询问用户，或根据文件名推断并让用户确认
- **文件路径**：确认文件存在且可读

若用户一次提供多个文件，批量收集后统一处理，不逐个打断。

---

## 第三步 — 逐期次处理

对每个期次的 .xmind 文件执行：

### 3.1 解析 .xmind 文件

.xmind 文件是 ZIP 压缩包，读取其中的 `content.json`：

```python
import zipfile, json

with zipfile.ZipFile(xmind_path) as z:
    data = json.loads(z.read('content.json').decode('utf-8'))

root_topic = data[0]['rootTopic']
```

遍历节点树，提取 模块 → 子功能 → 用例标题 的层级结构。

### 3.2 提炼 summary.md

基于节点树内容，生成结构化摘要：

```markdown
# <产品名称> · <期次> 用例摘要

## 涉及模块
- 模块A（N 条用例）
- 模块B（N 条用例）

## 各模块功能点

### 模块A
- 子功能1：用例标题1、用例标题2...
- 子功能2：...

### 模块B
...

## 统计
- 模块数：N
- 用例总数：N
```

### 3.3 写入知识库

```
~/.claude/test-knowledge-base/<产品名称>/history/<期次>/summary.md   ← 写入提炼内容
~/.claude/test-knowledge-base/<产品名称>/history/<期次>/test_cases.xmind ← 复制原文件
```

若目标期次目录已存在，询问用户是否覆盖。

---

## 第四步 — 更新 index.json

汇总所有已处理期次，更新产品的 `index.json`：

- **新产品**：创建 `index.json`，录入所有模块
- **已有产品**：
  - 新模块：追加到 `modules`
  - 已有模块：在 `periods` 中追加本次期次，按实际内容更新 `summary`

**index.json 结构：**
```json
{
  "product": "产品名称",
  "modules": {
    "模块名": {
      "periods": ["2025-03", "2025-06"],
      "summary": "该模块的功能简述（从用例标题归纳）"
    }
  }
}
```

`summary` 字段从用例标题中归纳功能要点，简洁描述模块覆盖的核心功能，不超过 50 字。

---

## 第五步 — 生成/更新 style.json

从所有导入的 .xmind 用例标题中提炼风格指纹：

- **granularity**：用例粒度，观察是否每个边界条件单独一条，还是合并描述
- **title_pattern**：标题句式，如"动词+对象+条件"或"场景描述"
- **terminology**：特定术语映射，从高频词汇中识别产品专有叫法

若 `style.json` 已存在（产品已有记录），与现有内容合并，保留已有 terminology，更新 `updated_at`。

**style.json 结构：**
```json
{
  "granularity": "...",
  "title_pattern": "...",
  "expected_pattern": "（历史 xmind 无预期结果，此字段暂留空待 gen-testcases 补充）",
  "terminology": {},
  "updated_at": "YYYY-MM-DD"
}
```

> 注意：.xmind 思维导图通常只有用例标题，没有预期结果，因此 `expected_pattern` 在初始化阶段无法提炼，留空即可，gen-testcases skill 生成首期用例后会自动补充。

---

## 第六步 — 输出汇总报告

完成后告知用户：

```
知识库初始化完成

产品：<产品名称>
已导入期次：
  - 2025-03：模块 A（12条）、模块 B（8条），共 20 条用例
  - 2025-06：模块 A（15条）、模块 C（10条），共 25 条用例

index.json：新增模块 3 个，更新模块 1 个
style.json：已生成风格指纹

知识库路径：~/.claude/test-knowledge-base/<产品名称>/
后续使用 gen-testcases skill 生成新期次用例时，将自动感知以上历史记录。
```

---

## 注意事项

- 仅处理 .xmind 格式文件；若用户提供其他格式，告知暂不支持并建议转换
- 解析时只读取 `content.json` 中的节点标题，不依赖任何 XMind 私有格式
- 若同一模块在多个期次出现，`index.json` 中合并记录，`periods` 按时间顺序排列
- 导入过程不修改用户的原始 .xmind 文件，只复制到知识库目录
