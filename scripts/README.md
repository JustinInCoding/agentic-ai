# Markdown 文档标题汇总脚本使用手册

## 概述

`list_md_titles_enhanced.sh` 是一个功能强大的 Bash 脚本，用于扫描和汇总目录中的所有 Markdown (.md) 文档，提取文件路径和标题信息，支持多种输出格式和过滤选项。

## 快速开始

### 基本使用

```bash
# 扫描当前目录
./scripts/list_md_titles_enhanced.sh

# 扫描指定目录
./scripts/list_md_titles_enhanced.sh -d ./openclaw-infra
```

### 输出示例

```
📚 扫描目录: .
====================

📄 ./README.md
   └─ # 🦞 Agentic AI Architect

📄 ./CLAUDE.md
   └─ # CLAUDE.md

📄 ./financial-automation/README.md
   └─ # Financial Expense Automation

====================
📊 统计信息：
   总文件数: 95
   有标题: 82
   无标题: 13
✅ 扫描完成
```

## 命令行参数

### 选项说明

| 参数 | 长格式 | 说明 | 示例 |
|------|--------|------|------|
| `-d` | `--directory` | 指定要扫描的目录 | `-d ./openclaw-infra` |
| `-f` | `--filter` | 只显示包含关键词的标题 | `-f "实验手册"` |
| `--json` | - | 输出为 JSON 格式 | `--json > docs.json` |
| `--csv` | - | 输出为 CSV 格式 | `--csv > docs.csv` |
| `--no-stats` | - | 不显示统计信息 | `--no-stats` |
| `-h` | `--help` | 显示帮助信息 | `--help` |

### 参数组合使用

```bash
# 扫描特定目录并过滤关键词
./scripts/list_md_titles_enhanced.sh -d ./openclaw-infra -f "安全"

# 输出 JSON 格式到文件
./scripts/list_md_titles_enhanced.sh --json > documentation.json

# 生成 CSV 报表（不显示统计信息）
./scripts/list_md_titles_enhanced.sh --csv --no-stats > report.csv
```

## 输出格式详解

### 1. 树形格式（默认）

**特点：** 直观易读，适合终端查看

```bash
./scripts/list_md_titles_enhanced.sh
```

**输出结构：**
```
📚 扫描目录: .
====================

📄 文件路径
   └─ 文件标题

（重复...）

====================
📊 统计信息：
   总文件数: X
   有标题: Y  
   无标题: Z
✅ 扫描完成
```

### 2. JSON 格式

**特点：** 结构化数据，便于程序处理

```bash
./scripts/list_md_titles_enhanced.sh --json
```

**输出结构：**
```json
{
  "scan_directory": ".",
  "total_files": 95,
  "files_with_titles": 82,
  "files_without_titles": 13,
  "files": [
    {
      "path": "README.md",
      "title": "# 🦞 Agentic AI Architect",
      "has_title": true
    },
    {
      "path": "some/file.md",
      "title": "无标题",
      "has_title": false
    }
  ]
}
```

**用途：**
- 数据分析
- 与其他工具集成
- 生成文档索引

### 3. CSV 格式

**特点：** 表格数据，适合 Excel 分析

```bash
./scripts/list_md_titles_enhanced.sh --csv
```

**输出结构：**
```csv
路径,标题,有标题
"README.md","# 🦞 Agentic AI Architect",true
"CLAUDE.md","# CLAUDE.md",true
"some/file.md","无标题",false
```

**用途：**
- 导入到 Excel
- 数据分析
- 生成报表

## 实用场景

### 场景 1：生成项目文档目录

```bash
# 生成完整的文档索引
./scripts/list_md_titles_enhanced.sh > docs_index.txt

# 或者生成 JSON 格式用于网页展示
./scripts/list_md_titles_enhanced.sh --json > docs_index.json
```

### 场景 2：查找特定主题文档

```bash
# 查找所有"实验手册"相关的文档
./scripts/list_md_titles_enhanced.sh -f "实验手册"

# 查找所有"配置"相关的文档  
./scripts/list_md_titles_enhanced.sh -f "配置"
```

### 场景 3：检查文档完整性

```bash
# 查看统计信息，关注"无标题"文档数量
./scripts/list_md_titles_enhanced.sh

# 找出所有没有标题的文档
./scripts/list_md_titles_enhanced.sh | grep "无标题"
```

### 场景 4：生成文档报表

```bash
# 生成 CSV 报表用于分析
./scripts/list_md_titles_enhanced.sh --csv > doc_report.csv

# 使用 JSON 进行数据分析
./scripts/list_md_titles_enhanced.sh --json | jq '.files | length'
```

### 场景 5：扫描子项目文档

```bash
# 只扫描 openclaw-infra 的文档
./scripts/list_md_titles_enhanced.sh -d ./openclaw-infra

# 扫描 financial-automation 并过滤
./scripts/list_md_titles_enhanced.sh -d ./financial-automation -f "API"
```

### 场景 6：生成导航文档

```bash
# 生成简洁的文档列表（无统计信息）
./scripts/list_md_titles_enhanced.sh --no-stats > navigation.txt
```

## 高级用法

### 与其他工具组合

**1. 使用 jq 处理 JSON 输出**

```bash
# 提取所有文档路径
./scripts/list_md_titles_enhanced.sh --json | jq -r '.files[].path'

# 统计有标题的文档数量
./scripts/list_md_titles_enhanced.sh --json | jq '.files_with_titles'

# 查找特定路径的文档
./scripts/list_md_titles_enhanced.sh --json | jq '.files[] | select(.path | contains("openclaw"))'
```

**2. 使用 grep 过滤输出**

```bash
# 查找包含"部署"的文档
./scripts/list_md_titles_enhanced.sh | grep -i "部署"

# 只显示有标题的文档
./scripts/list_md_titles_enhanced.sh | grep -v "无标题"
```

**3. 重定向到文件**

```bash
# 生成文档清单
./scripts/list_md_titles_enhanced.sh > DOCUMENTATION.txt

# 生成 JSON 数据文件
./scripts/list_md_titles_enhanced.sh --json > documentation.json

# 生成 CSV 报表
./scripts/list_md_titles_enhanced.sh --csv > documentation.csv
```

**4. 与文本处理工具结合**

```bash
# 统计文档数量
./scripts/list_md_titles_enhanced.sh | grep -c "📄"

# 提取所有文档路径
./scripts/list_md_titles_enhanced.sh | grep "📄" | sed 's/📄 //; s/ └─.*//'
```

### 自动化脚本集成

**1. 在 Shell 脚本中使用**

```bash
#!/bin/bash
# 检查项目文档完整性

TOTAL_DOCS=$(./scripts/list_md_titles_enhanced.sh --json | jq '.total_files')
TITLED_DOCS=$(./scripts/list_md_titles_enhanced.sh --json | jq '.files_with_titles')

echo "文档覆盖率: $(awk "BEGIN {printf \"%.1f%%\", $TITLED_DOCS/$TOTAL_DOCS*100}")"
```

**2. 在 CI/CD 中使用**

```bash
# 检查是否有无标题的文档
UNTITLED=$(./scripts/list_md_titles_enhanced.sh --json | jq '.files_without_titles')
if [ "$UNTITLED" -gt 0 ]; then
    echo "发现 $UNTITLED 个无标题文档"
    exit 1
fi
```

## 技术细节

### 扫描规则

**包含：**
- 所有以 `.md` 结尾的文件
- 递归扫描子目录

**排除：**
- `node_modules/` - Node.js 依赖
- `.git/` - 版本控制目录  
- `.venv/` - Python 虚拟环境
- `runtime/` - 运行时生成文件

### 标题提取规则

1. **查找第一个一级标题**：以 `# ` 开头的行
2. **清理格式**：去除 `#` 符号和前后空格
3. **无标题处理**：如果未找到标题，显示"无标题"

```bash
# 支持的标题格式
# 这是标题     ✓
## 这是二级标题   ✗ （只识别一级标题）
#标题        ✓ （无空格也支持）
```

### 路径处理

- **相对路径**：自动计算相对于扫描目录的路径
- **路径清理**：去除 `./` 前缀
- **特殊字符**：支持中文和特殊字符

## 故障排除

### 常见问题

**1. 权限被拒绝**

```bash
# 错误信息
bash: ./scripts/list_md_titles_enhanced.sh: Permission denied

# 解决方案
chmod +x ./scripts/list_md_titles_enhanced.sh
```

**2. 目录不存在**

```bash
# 错误信息  
❌ 错误：目录 './some-dir' 不存在

# 解决方案
# 检查目录路径是否正确
ls -la ./some-dir
```

**3. 中文显示乱码**

```bash
# 解决方案：设置 UTF-8 编码
export LANG=en_US.UTF-8
export LC_ALL=en_US.UTF-8

# 或者在 zsh 中
export LANG=zh_CN.UTF-8
export LC_ALL=zh_CN.UTF-8
```

**4. jq 命令未找到**

```bash
# 错误信息
jq: command not found

# 解决方案：安装 jq
# macOS
brew install jq

# Ubuntu/Debian
sudo apt-get install jq
```

### 调试技巧

**1. 查看脚本执行过程**

```bash
# 启用调试模式
bash -x ./scripts/list_md_titles_enhanced.sh
```

**2. 检查脚本语法**

```bash
# 语法检查
bash -n ./scripts/list_md_titles_enhanced.sh
```

**3. 测试特定目录**

```bash
# 在小目录上测试
mkdir -p test_docs
echo "# Test" > test_docs/test.md
./scripts/list_md_titles_enhanced.sh -d test_docs
```

## 性能说明

### 扫描速度

- **小项目**（< 100 文件）：即时完成
- **中型项目**（100-1000 文件）：1-3 秒
- **大型项目**（> 1000 文件）：可能需要更长时间

### 优化建议

1. **缩小扫描范围**：指定具体目录而非根目录
2. **使用过滤**：减少输出处理时间
3. **避免重复扫描**：将结果保存到文件

## 扩展和定制

### 修改扫描规则

编辑脚本中的 `find` 命令：

```bash
# 当前设置
find "$TARGET_DIR" -type f -name "*.md" ! -path "*/node_modules/*" ! -path "*/.git/*" ! -path "*/.venv/*" ! -path "*/runtime/*"

# 添加更多排除目录
! -path "*/another_dir/*" ! -path "*/build/*"
```

### 修改标题识别

编辑标题提取逻辑：

```bash
# 当前只识别一级标题
first_title=$(grep -m 1 "^# " "$md_file" 2>/dev/null || echo "")

# 修改为识别所有级别标题
first_title=$(grep -m 1 "^#" "$md_file" 2>/dev/null || echo "")
```

### 添加新输出格式

参考现有的 JSON 和 CSV 实现，添加新的格式分支。

## 版本信息

- **当前版本**：1.0
- **最后更新**：2026-07-12
- **兼容性**：Bash 4.0+, macOS Linux

## 相关资源

- **项目位置**：`/Users/justinwang/Developer/AIWorkspace/agentic-ai/scripts/`
- **脚本文件**：`list_md_titles_enhanced.sh`
- **相关文档**：项目 CLAUDE.md, README.md

## 支持和反馈

如果遇到问题或有改进建议，请：

1. 检查本文档的故障排除部分
2. 查看脚本的帮助信息：`--help`
3. 在项目仓库提交 Issue

---

**注意**：本脚本专为 Agentic AI Architect 项目设计，但也可用于其他 Markdown 项目的文档管理。